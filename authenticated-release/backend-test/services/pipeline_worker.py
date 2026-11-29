"""Run existing fixed-path modules inside a copied, isolated backend package."""
import argparse
import json
from pathlib import Path
import sys
import traceback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['preparation', 'forecast', 'simulation_inputs', 'simulation_validation', 'simulation'])
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        if args.stage == 'preparation':
            from analytics.data_preparation.customer_location import run_customer_location_preparation
            run_customer_location_preparation()
        elif args.stage == 'forecast':
            from analytics.forecasting.portfolio_runner import run_portfolio_forecasting
            from analytics.forecasting.final_forecast_generator import main as forecast
            run_portfolio_forecasting(resume=False)
            sys.argv = ['forecast', '--horizon-weeks', '52']
            forecast()
        elif args.stage == 'simulation_inputs':
            from analytics.data_preparation.simulation_input_builder import main as build
            sys.argv = ['build', '--require-forecast']
            build()
        elif args.stage == 'simulation_validation':
            import pandas as pd
            from analytics.simulation.validation import validate_simulation_inputs, production_ready, blockers
            inputs = root / 'data/outputs/simulation_inputs'
            read = lambda name: pd.read_csv(inputs / f'SIM_{name}.csv', low_memory=False)
            report = validate_simulation_inputs(read('DEMAND_INPUT'), read('INVENTORY_POLICY'),
                read('HUB_REGION_MAP'), read('PRODUCT_MASTER'), read('CLIENT_LEAD_TIME_RULES'), read('SATELLITE_PRODUCT_POLICY'))
            report.to_csv(inputs / 'WORKFLOW_PREFLIGHT.csv', index=False)
            if not production_ready(report):
                checks = ', '.join(blockers(report).Check_ID.astype(str))
                raise ValueError('Simulation input validation failed: ' + checks)
        else:
            from analytics.simulation.runner import main as simulate
            sys.argv = ['simulate', '--scenario', 'BOTH', '--seed', str(args.seed)]
            simulate()
        result = {'status': 'READY'}
    except Exception as exc:
        traceback.print_exc()  # Retained private stage log, never an API stack trace.
        safe = str(exc).replace(str(root), '<workspace>').splitlines()[0][:500] if isinstance(exc, (ValueError, FileNotFoundError, ImportError)) else 'Stage could not complete; inspect the retained stage log.'
        result = {'status': 'NOT_READY', 'blocker': safe}
    (root / f'{args.stage}_result.json').write_text(json.dumps(result))
    if result['status'] != 'READY':
        sys.exit(1)


if __name__ == '__main__':
    main()
