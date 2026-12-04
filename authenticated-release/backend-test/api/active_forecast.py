"""Approved immutable research forecast. No model execution or database writes."""
import csv
import hashlib
import io
import json
import os
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from database.database import get_db
from api.forecast_history import datamart_weekly_history

FORECAST_SHA256 = '985d1acaa5c0bea581ef19599bd89ef548946f017781613581b8255f0103c8d9'
SELECTION_SHA256 = '54667a3fafebac38c3b80fedf43a54e70f0ec58684d762335d0b623e9705b8ba'
FORECAST_SIZE = 7_919_391
SELECTION_SIZE = 572_079
PACKAGE_ID = 'a1fcd897594e670effd063b27a28b80e5394d35e82302a420febd033c17b4982'
router = APIRouter(prefix='/api')
MODEL_NAMES = {'SARIMA':'SARIMA', 'EXPONENTIAL_SMOOTHING':'Exponential Smoothing'}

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
        for key in ('Selected_Model','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status'):
            if len({row[key] for row in group})!=1:
                raise ValueError('Inconsistent product model')
    metrics={row['Product_ID']:row for row in selection}
    if len(metrics)!=len(selection) or set(metrics)!=set(products):
        raise ValueError('Selection coverage mismatch')
    for product,group in products.items():
        if metrics[product]['Selected_Model']!=group[0]['Selected_Model']:
            raise ValueError('Selection model mismatch')
    return rows, products, weeks, metrics

def evidence(access_token=None):
    if owner_acceptance().get('research_selection')!='APPROVED':
        raise HTTPException(503,'Research forecast selection is not approved.')
    raw=verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',FORECAST_SHA256,access_token)
    selection=verified_bytes('MEDTEK_ACTIVE_SELECTION_PATH',SELECTION_SHA256,access_token)
    try:
        return parse_evidence(raw,selection)
    except (ValueError, KeyError, ArithmeticError):
        raise HTTPException(503,'Active Sales Forecast validation failed. No values have been substituted.') from None

@router.get('/forecast-options')
def options(request: Request, include_default_forecast: bool = False):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    rows,products,weeks,metrics=evidence(access_token)
    response = {'periods':sorted({week[:4] for week in weeks}), 'products':['All Products',*sorted(products)], 'regions':['All Regions']}
    if include_default_forecast:
        response['defaultForecast'] = forecast(
            request,
            period=max(week[:4] for week in weeks), product='All Products',
            region='All Regions', include_history=False, db=None,
        )
        # The full model diagnostics remain available on product selection.
        response['defaultForecast']['provenance'].pop('modelDetails', None)
    return response

@router.get('/forecasts')
def forecast(request: Request, period: str=Query(...), product: str=Query(...), region: str=Query(...), include_history: bool=False, db: Session=Depends(get_db)):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    rows,products,weeks,metrics=evidence(access_token)
    if period not in {week[:4] for week in weeks} or region!='All Regions':
        raise HTTPException(400,'Requested period or regional allocation is not available for the active Sales Forecast.')
    if product!='All Products' and product not in products:
        raise HTTPException(404,'Product is not in the active Sales Forecast.')
    selected={key:group for key,group in products.items() if product=='All Products' or key==product}
    totals=defaultdict(Decimal)
    for group in selected.values():
        for row in group:
            if row['Forecast_Week'].startswith(period+'-'):
                totals[row['Forecast_Week']]+=Decimal(row['Forecast_Qty'])
    series=[{'period':week,'forecast':float(total)} for week,total in sorted(totals.items())]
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
    return {
        'id':f'sales-forecast:{FORECAST_SHA256}:{period}:{product}:{region}',
        'filters':{'period':period,'product':product,'region':region},
        'demand':float(sum(totals.values())), 'products':len(selected), 'horizon':len(series),
        'simulationDemand':None,'simulationEligibleProducts':None,'regions':None,
        'selectedModel':MODEL_NAMES[selected[product][0]['Final_Model_Used']] if product!='All Products' else 'Per-product selection',
        'productModels':[{'product':key,'model':MODEL_NAMES[group[0]['Final_Model_Used']]} for key,group in sorted(selected.items())],
        'methodology':{'frequency':'weekly','forecastYear':int(period),'demandBasis':'Verified saved product × week forecast; mixed base units, not revenue. Regional allocation is not activated.',
            'initialTrainingWeeks':None,'validationHorizonWeeks':None,'completedFolds':int(metrics[product]['Backtest_Folds']) if product!='All Products' else None,
            'biasUnit':'base units','biasDefinition':'Mean(actual - forecast); positive means underforecasting. Metrics are saved per-product backtests, not forecast-year realized accuracy.'},
        'series':history+series,'performance':performance,
        **({'historicalContext':context} if include_history else {}),
        'provenance':{'artifact':'SCENARIO_A_FORECAST.csv','sha256':FORECAST_SHA256,'packageId':PACKAGE_ID,'selectionSha256':SELECTION_SHA256,
            'researchSelection':owner_acceptance()['research_selection'],'companyImplementationApproval':owner_acceptance()['company_implementation_approval'],
            'originalCatalogSelection':'PENDING_PRESERVED','scope':'RESEARCH_ONLY',
            'modelDetails':[{key:group[0][key] for key in ('Product_ID','Selected_Model','Selected_Configuration','Final_Model_Used','Final_Configuration_Used','Final_Fit_Status','Fallback_Reason','Training_Start_Week','Training_End_Week','Training_Weeks')} for group in selected.values()]},
    }

@router.get('/forecasts/export')
def export_forecast(request: Request):
    access_token = getattr(request.state, 'medtek_storage_access_token', None)
    evidence(access_token)
    return Response(verified_bytes('MEDTEK_ACTIVE_FORECAST_PATH',FORECAST_SHA256,access_token),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="medtek-sales-forecast.csv"','Cache-Control':'private, no-store'})
