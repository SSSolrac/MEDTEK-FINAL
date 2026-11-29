"""Assess raw-row September-only eligibility without trusting full-year flags.

This is feasibility evidence, not source authentication or fitted predictions.
"""
from collections import defaultdict,Counter
from datetime import datetime,date
import math

def prefix_check(rows,year=2025):
    cutoff=date(year,9,30);end=date(year,10,31);parsed=[];reasons=Counter()
    for i,row in enumerate(rows,2):
        try:
            d=row['invoice_date'];d=d.date() if isinstance(d,datetime) else d if isinstance(d,date) else date.fromisoformat(d)
            if d>end:continue
            if str(row.get('is_invoice_cancelled')).strip() not in {'0','0.0','False'}:raise ValueError('CANCELLED_OR_CANCELLATION_STATUS_UNKNOWN')
            if row.get('Data_Table')=='Credit Memo':raise ValueError('CREDIT_MEMO_EXCLUDED')
            product=row['invoice_item_id'];code=row['uom_code'];base=row['uom_base']
            if not all(isinstance(v,str) and v.strip() for v in [product,code,base]):raise ValueError('MISSING_PRODUCT_OR_UNIT')
            q=float(row['invoice_item_quantity']);factor=float(row['uom_qty']);stored=float(row['invoice_item_quantity_uom_item_base'])
            if not all(math.isfinite(v) for v in [q,factor,stored]) or q<0 or factor<=0 or stored<0 or not math.isclose(q*factor,stored,rel_tol=0,abs_tol=1e-6):raise ValueError('BASE_UOM_ARITHMETIC_OR_QUANTITY_INVALID')
            parsed.append({'excel_row':i,'date':d,'product':product,'code':code,'base':base,'factor':factor,'quantity':stored})
        except (ValueError,TypeError,KeyError) as exc:reasons[str(exc)]+=1
    prefix=[r for r in parsed if r['date']<=cutoff];target=[r for r in parsed if r['date']>cutoff]
    maps=defaultdict(set)
    for r in prefix:maps[(r['product'],r['code'])].add((r['base'],r['factor']))
    contracts={key:next(iter(values)) for key,values in maps.items() if len(values)==1}
    train=[r for r in prefix if contracts.get((r['product'],r['code']))==(r['base'],r['factor'])]
    matched=[];held=[]
    for r in target:
        if contracts.get((r['product'],r['code']))==(r['base'],r['factor']):matched.append(r)
        else:held.append(r)
    months=defaultdict(set);units=defaultdict(set)
    for r in train:months[r['product']].add(r['date'].strftime('%Y-%m'));units[r['product']].add(r['base'])
    return {'cutoff':cutoff.isoformat(),'target_end':end.isoformat(),'raw_prefix_usable_rows':len(train),'raw_target_compatible_rows':len(matched),'target_held_new_or_changed_unit_rows':len(held),
        'raw_target_compatible_products':len({r['product'] for r in matched}),'training_products':len(months),'maximum_training_months':max(map(len,months.values()),default=0),
        'ambiguous_training_unit_products':sum(len(v)!=1 for v in units.values()),'rejected_row_reasons':dict(reasons),'full_year_flags_consumed':False,
        'status':'NOT_VERIFIED','remaining_blockers':['FINAL_SNAPSHOT_CANCELLATION_AND_RAW_TRANSFORMATION_AS_OF_SEPTEMBER_NOT_AUTHENTICATED','ONLY_NINE_OBSERVED_2025_TRAINING_MONTHS_FOR_YEARLY_SEASONAL_VALIDATION','2021_2024_CONSTRUCTED_SCENARIO_HISTORY_IS_NOT_AUTHENTIC_OBSERVED_TRAINING_HISTORY'],
        'real_fits_executed':0,'held_target_rows':[{'excel_row':r['excel_row'],'product':r['product'],'date':r['date'].isoformat()} for r in held]}
