"""Approved immutable research forecast. No model execution or database writes."""
import csv
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from database.database import get_db
from api.forecast_history import datamart_weekly_history

FORECAST_SHA256 = '985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9'
SELECTION_SHA256 = '54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba'
FORECAST_SIZE = 7_919_391
SELECTION_SIZE = 572_079
REGIONAL_SHARES_SHA256 = '77fb17945fb09376bc406fdebffafcef34ca011a5a892cc1d5429c62feaef3bf'
REGIONAL_SHARES_SIZE = 208_015
# Observed share values are stored to 18 decimal places. Their exact decimal
# sum can exceed 1 by a few units in the final stored place due to rounding.
# Accept only that representation noise; do not normalize or alter any share.
REGIONAL_SHARE_ROUNDING_TOLERANCE = Decimal('0.000000000000001')
GEOGRAPHIC_REGIONS = (
    'CENTRAL LUZON', 'MINDANAO', 'NCR', 'NORTH LUZON',
    'NORTH VISAYAS', 'SOUTH LUZON', 'SOUTH VISAYAS',
)
PACKAGE_ID = 'a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982'
router = APIRouter(prefix='/api')
MODEL_NAMES = {'SARIMA':'SARIMA', 'EXPONENTIAL_SMOOTHING':'Exponential Smoothing'}

def model_assignment_counts(products):
    """Count each SKU once, keeping selection and actual fallback separate."""
    selected = Counter()
    final = Counter()
    fallbacks = 0
    for rows in products.values():
        row = rows[0]
        selected[row['Selected_Model']] += 1
        final[row['Final_Model_Used']] += 1
        if row['Final_Fit_Status'].startswith('FALLBACK'):
            fallbacks += 1
    return {
        'products': len(products),
        'selected': {name: selected[name] for name in sorted(set(MODEL_NAMES) | set(selected))},
        'final': {name: final[name] for name in sorted(set(MODEL_NAMES) | set(final))},
        'fallbacks': fallbacks,
    }

@router.get('/acceptance')
def owner_acceptance():
    path=Path(__file__).resolve().parents[2]/'ops/owner_acceptance.json'
    try:
        record=json.loads(path.read_text())
        if record['schema']!='MEDTEK_OWNER_ACCEPTANCE_V1' or record['forecast_sha256']!=FORECAST_SHA256:
            raise ValueError('Acceptance binding mismatch')
        return record
    except (OSError,ValueError,KeyError):
        raise HTTPException(503,'Owner acceptance record is unavailable.') from None

def verified_bytes(variable, expected, access_token=None):
    if os.getenv("MEDTEK_EVIDENCE_STORAGE_MODE", "").strip().lower() == "supabase":
        size = {
            FORECAST_SHA256: FORECAST_SIZE,
            SELECTION_SHA256: SELECTION_SIZE,
            REGIONAL_SHARES_SHA256: REGIONAL_SHARES_SIZE,
        }.get(expected)
        if size is None:
            raise HTTPException(503, 'Verified active Sales Forecast evidence unavailable.')
        try:
            from supabase_private_evidence import (
                PrivateEvidenceError,
                read_verified_bytes,
            )

            return read_verified_bytes(access_token, expected, size)
        except (ImportError, RuntimeError):
            raise HTTPException(503, 'Verified active Sales Forecast evidence unavailable. No archived forecast has been substituted.') from None
    path = Path(os.environ.get(variable, '')).resolve()
    try:
        stat = path.stat()
        return _read_verified(
            str(path), expected, stat.st_size, stat.st_mtime_ns,
            stat.st_ctime_ns, getattr(stat, 'st_ino', 0),
        )
    except OSError:
        raise HTTPException(503, 'Verified active Sales Forecast evidence unavailable. No archived forecast has been substituted.') from None

@lru_cache(maxsize=4)
def _read_verified(path_text, expected, size, modified_ns, changed_ns, inode):
    path = Path(path_text)
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('Evidence checksum mismatch')
        return raw
    except (OSError, ValueError):
        raise HTTPException(503, 'Verified active Sales Forecast evidence unavailable. No archived forecast has been substituted.') from None

@lru_cache(maxsize=1)
def parse_evidence(raw, selection_raw):
    rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    selection = list(csv.DictReader(io.StringIO(selection_raw.decode('utf-8-sig'))))
    if not rows or not selection:
        raise ValueError('Empty evidence')
    products = defaultdict(list)
    keys = set()
    for row in rows:
        product = row['Product_ID']
        week = date.fromisoformat(row['Forecast_Week'])
        quantity = Decimal(row['Forecast_Qty'])
        key = (product, week)
        if not product or product.strip() != product or week.weekday()!=6 or key in keys or not quantity.is_finite() or quantity<0:
            raise ValueError('Invalid product-week evidence')
        if row['Final_Model_Used'] not in MODEL_NAMES or row['Forecast_Status']!='READY' or row['Final_Fit_Status'] not in ('READY','FALLBACK_ES'):
            raise ValueError('Incomplete model evidence')
        keys.add(key); products[product].append(row)
    weeks = sorted({row['Forecast_Week'] for row in rows})
    for left,right in zip(weeks,weeks[1:]):
        if date.fromisoformat(right)-date.fromisoformat(left)!=timedelta(weeks=1):
            raise ValueError('Incomplete weekly horizon')
    for group in products.values():
        if sorted(row['Forecast_Week'] for row in group)!=weeks:
            raise ValueError('Inconsistent product coverage')
        for key in ('Selected_Model','Selected_Configuration','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status'):
            if len({row[key] for row in group})!=1:
                raise ValueError('Inconsistent product model')
    metrics={row['Product_ID']:row for row in selection}
    if len(metrics)!=len(selection) or set(metrics)!=set(products):
        raise ValueError('Selection coverage mismatch')
    for product,group in products.items():
        record = metrics[product]
        if (record['Selected_Model'] != group[0]['Selected_Model']
                or record['Selected_Configuration'] != group[0]['Selected_Configuration']):
            raise ValueError('Selection model mismatch')
        validate_assignment(record, group[0])
    return rows, products, weeks, metrics


def validate_assignment(record, row):
    selected = record['Selected_Model']
    fallback = row['Final_Fit_Status'] == 'FALLBACK_ES'
    if selected not in MODEL_NAMES or (fallback and selected != 'SARIMA'):
        raise ValueError('Unknown model selection or fallback')
    if row['Final_Model_Used'] != ('EXPONENTIAL_SMOOTHING' if fallback else selected):
        raise ValueError('Final model does not match fit status')
    folds = int(record['Backtest_Folds'])
    if (folds <= 0 or int(record['Backtest_Observations']) != folds * 13
            or int(record['SARIMA_Valid_Folds']) != folds):
        raise ValueError('Incompatible validation coverage')
    prefix = 'ES' if selected == 'EXPONENTIAL_SMOOTHING' else selected
    for metric in ('MAE', 'RMSE', 'MAPE', 'Forecast_Bias'):
        if record['Selected_' + metric] != record[prefix + '_' + metric]:
            raise ValueError('Selected validation metric mismatch')
        for family in ('ES', 'SARIMA'):
            value = record[family + '_' + metric]
            if not value and metric == 'MAPE':
                continue
            number = Decimal(value)
            if not number.is_finite() or (metric != 'Forecast_Bias' and number < 0):
                raise ValueError('Invalid saved validation metric')

@lru_cache(maxsize=1)
def parse_regional_shares(raw):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required = {
        'Product_ID', 'Customer_Region', 'Observed_Regional_Share',
        'Is_Geographic_Region',
    }
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError('Regional share evidence schema mismatch')
    shares = defaultdict(dict)
    for row in reader:
        geographic = row['Is_Geographic_Region'].strip().lower()
        if geographic not in {'true', 'false'}:
            raise ValueError('Invalid geographic region flag')
        if geographic == 'false':
            continue
        product = row['Product_ID']
        region = row['Customer_Region']
        share = Decimal(row['Observed_Regional_Share'])
        if (not product or product.strip() != product or region not in GEOGRAPHIC_REGIONS
                or not share.is_finite() or share <= 0 or share > 1
                or region in shares[product]):
            raise ValueError('Invalid regional share record')
        shares[product][region] = share
    if any(
        sum(regions.values(), Decimal('0')) > 1 + REGIONAL_SHARE_ROUNDING_TOLERANCE
        for regions in shares.values()
    ):
        raise ValueError('Geographic shares exceed product total')
    if not shares:
        raise ValueError('No geographic shares in evidence')
    return {product: dict(regions) for product, regions in shares.items()}

def evidence(access_token=None):
    if owner_acceptance().get('research_selection')!='APPROVED':
        raise HTTPException(503,'Research forecast selection is not approved.')
    raw=verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',FORECAST_SHA256,access_token)
    selection=verified_bytes('MEDTEK_ACTIVE_SELECTION_PATH',SELECTION_SHA256,access_token)
    shares_raw=verified_bytes('MEDTEK_REGIONAL_SHARES_PATH',REGIONAL_SHARES_SHA256,access_token)
    try:
        rows,products,weeks,metrics=parse_evidence(raw,selection)
        shares=parse_regional_shares(shares_raw)
        if not set(shares).issubset(products):
            raise ValueError('Regional shares include products outside active forecast')
        return rows,products,weeks,metrics,shares
    except (ValueError, KeyError, ArithmeticError, TypeError):
        raise HTTPException(503,'Active Sales Forecast validation failed. No values have been substituted.') from None

@router.get('/forecast-options')
def options(request: Request, include_default_forecast: bool = False):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    rows,products,weeks,metrics,shares=evidence(access_token)
    response = {'periods':sorted({week[:4] for week in weeks}), 'products':['All Products',*sorted(products)], 'regions':['All Regions',*GEOGRAPHIC_REGIONS]}
    if getattr(request.app.state, 'local_forecast_context', False):
        response['localForecastContext'] = True
        if include_default_forecast:
            display = request.app.state.forecast_product_display(access_token, products)
            if display:
                response['productDisplay'] = display
            catalog = request.app.state.forecast_categories(access_token, products)
            response['salesCategories'] = {
                sku: catalog.get(sku, {"group": "Unclassified", "status": "Unclassified", "labels": []})
                for sku in products
            }
    if include_default_forecast:
        response['defaultForecast'] = forecast(
            request,
            period=max(week[:4] for week in weeks), product='All Products',
            region='All Regions', include_history=False, db=None,
        )
        # The full model diagnostics remain available on product selection.
        response['defaultForecast']['provenance'].pop('modelDetails', None)
    return response

@router.get('/forecast-trace')
def forecast_trace(request: Request, period: str, product: str, region: str,
                   quantity: str = Query(..., max_length=19),
                   view: Literal['weekly', 'monthly', 'annual'] = 'weekly',
                   precision: int = Query(0, ge=0, le=3),
                   category: str = Query('', max_length=200), unit: str = Query('', max_length=40)):
    """Search pinned individual SKU periods without combining incompatible units."""
    from api.forecast_trace import trace_candidates

    token = getattr(request.state, 'medtek_storage_access_token', None)
    _, products, weeks, _, shares = evidence(token)
    if period not in {week[:4] for week in weeks} or region not in {'All Regions', *GEOGRAPHIC_REGIONS}:
        raise HTTPException(400, 'Unsupported forecast period or region.')
    if product != 'All Products' and product not in products:
        raise HTTPException(404, 'Unknown forecast product.')
    metadata_provider = getattr(request.app.state, 'forecast_trace_metadata', None)
    metadata = metadata_provider(token, products) if metadata_provider else {}
    if (category or unit) and not metadata:
        raise HTTPException(503, 'Forecast category and unit references are unavailable.')
    allowed = {sku for sku, item in metadata.items()
               if (not category or item['category'] == category) and (not unit or item['unit'] == unit)}
    try:
        result = trace_candidates(products, shares, product=product, region=region,
                                  year=period, view=view, quantity=quantity, precision=precision,
                                  allowed_products=allowed if category or unit else None)
    except (ValueError, ArithmeticError, KeyError):
        raise HTTPException(400, 'Invalid forecast trace request or saved quantity.') from None
    result['matches'] = [{**row, **metadata.get(row['product'], {})} for row in result['matches']]
    result['scope'].update({'category': category, 'unit': unit})
    return {**result, 'forecastSha256': FORECAST_SHA256, 'selectionSha256': SELECTION_SHA256,
            'regionalSharesSha256': REGIONAL_SHARES_SHA256 if region != 'All Regions' else None}

@router.get('/forecasts')
def forecast(request: Request, period: str=Query(...), product: str=Query(...), region: str=Query(...), include_history: bool=False, db: Session=Depends(get_db)):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    rows,products,weeks,metrics,shares=evidence(access_token)
    if period not in {week[:4] for week in weeks} or region not in {'All Regions', *GEOGRAPHIC_REGIONS}:
        raise HTTPException(400,'Requested period or region is not available for the active Sales Forecast.')
    if product!='All Products' and product not in products:
        raise HTTPException(404,'Product is not in the active Sales Forecast.')
    selected={key:group for key,group in products.items() if product=='All Products' or key==product}
    totals=defaultdict(Decimal)
    national_totals=defaultdict(Decimal)
    geographic_totals=defaultdict(Decimal)
    for group in selected.values():
        for row in group:
            if row['Forecast_Week'].startswith(period+'-'):
                week = row['Forecast_Week']
                quantity = Decimal(row['Forecast_Qty'])
                national_totals[week] += quantity
                product_shares = shares.get(row['Product_ID'], {})
                for allocated_region, share in product_shares.items():
                    geographic_totals[week] += quantity * share
                    if region == allocated_region:
                        totals[week] += quantity * share
                if region == 'All Regions':
                    totals[week] += quantity
    series=[{'period':week,'forecast':float(total)} for week,total in sorted(totals.items())]
    if not series:
        raise HTTPException(404, 'No verified regional allocation is available for this selection.')
    # Model and product counts describe the selected regional cohort. Keep
    # national_totals and geographic_totals based on the original selection
    # above so coverage still uses the national denominator.
    contributing = selected if region == 'All Regions' else {
        key: group for key, group in selected.items() if region in shares.get(key, {})
    }
    performance=[]
    if product!='All Products':
        for prefix,label in [('ES','Exponential Smoothing'),('SARIMA','SARIMA')]:
            item={'model':label}
            for output,column in [('mae','MAE'),('rmse','RMSE'),('mape','MAPE'),('bias','Forecast_Bias')]:
                value=metrics[product].get(prefix+'_'+column)
                number=Decimal(value) if value else None
                item[output]=float(number) if number is not None and number.is_finite() else None
            performance.append(item)
    history,context=datamart_weekly_history(db,date.fromisoformat(series[0]['period']),region,len(selected)) if include_history else ([],None)
    national_quantity = sum(national_totals.values())
    geographical_quantity = sum(geographic_totals.values())
    unallocated_quantity = max(Decimal('0'), national_quantity - geographical_quantity)
    regional_coverage = float(geographical_quantity / national_quantity * 100) if national_quantity else 0.0
    return {
        'id':f'sales-forecast:{FORECAST_SHA256}:{period}:{product}:{region}',
        'filters':{'period':period,'product':product,'region':region},
        'demand':float(sum(totals.values())), 'products':len(contributing), 'horizon':len(series),
        'simulationDemand':None,'simulationEligibleProducts':None,
        'regions':len(GEOGRAPHIC_REGIONS) if region == 'All Regions' else 1,
        'selectedModel':MODEL_NAMES[selected[product][0]['Final_Model_Used']] if product!='All Products' else 'Per-product selection',
        'modelAssignmentCounts':model_assignment_counts(contributing),
        'productModels':[{'product':key,'model':MODEL_NAMES[group[0]['Final_Model_Used']]} for key,group in sorted(contributing.items())],
        'methodology':{'frequency':'weekly','forecastYear':int(period),'demandBasis':'Verified saved product × week forecast; mixed base units, not revenue. Regional quantities use observed product-region sales shares from the verified 2021–2025 history; non-geographic and unmapped demand is not redistributed.',
            'initialTrainingWeeks':None,'validationHorizonWeeks':None,'completedFolds':int(metrics[product]['Backtest_Folds']) if product!='All Products' else None,
            'biasUnit':'base units','biasDefinition':'Mean(actual - forecast); positive means underforecasting. Metrics are saved per-product backtests, not forecast-year realized accuracy.'},
        'series':history+series,'performance':performance,
        'regionalAllocation':{'source':'Observed_Regional_Share from verified 2021–2025 historical sales','sha256':REGIONAL_SHARES_SHA256,
            'coveragePercent':regional_coverage,'unallocatedQuantity':float(unallocated_quantity),
            'disclosure':'Regional totals include only observed geographic shares; non-geographic and unmapped demand is not redistributed.'},
        **({'historicalContext':context} if include_history else {}),
        'provenance':{'artifact':'SCENARIO_A_FORECAST.csv','sha256':FORECAST_SHA256,'packageId':PACKAGE_ID,'selectionSha256':SELECTION_SHA256,
            'researchSelection':owner_acceptance()['research_selection'],'companyImplementationApproval':owner_acceptance()['company_implementation_approval'],
            'originalCatalogSelection':'PENDING_PRESERVED','scope':'RESEARCH_ONLY',
            'modelDetails':[{key:group[0][key] for key in ('Product_ID','Selected_Model','Selected_Configuration','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status','Fallback_Reason','Training_Start_Week','Training_End_Week','Training_Weeks')} for group in contributing.values()]},
    }

@router.get('/forecasts/export')
def export_forecast(request: Request):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    evidence(access_token)
    return Response(verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',FORECAST_SHA256,access_token),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="medtek-sales-forecast.csv"','Cache-Control':'private, no-store'})
