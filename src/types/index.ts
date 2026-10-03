export type Scenario = "Centralized" | "Decentralized";
export type Model = "SARIMA" | "Exponential Smoothing";
export interface Filters {
  period: string;
  product: string;
  region: string;
}
export interface Forecast {
  id: string;
  filters: Filters;
  demand: number;
  products: number;
  regions: number;
  selectedModel: Model | "Per-product selection";
  productModels: { product: string; model: Model }[];
  methodology: {
    frequency: "weekly";
    forecastYear: number;
    initialTrainingWeeks: number;
    validationHorizonWeeks: number;
    completedFolds: number | null;
    biasUnit: string;
    biasDefinition: string;
  };
  horizon: number;
  series: { period: string; historical?: number; forecast?: number }[];
  performance: {
    model: Model;
    mae: number;
    rmse: number;
    mape: number;
    bias: number;
  }[];
}
export type DataStatus = "READY" | "NOT_READY" | "LOADING" | "ERROR";
export type MetricValue = number | null | "NOT_READY";
export interface KPI {
  status?: DataStatus;
  key: string;
  label: string;
  unit: "peso" | "percent" | "days";
  centralized: MetricValue;
  decentralized: MetricValue;
  direction: "lower" | "higher" | "range";
  benchmark: number;
  upper?: number;
}
export interface Settings {
  replications?: number;
  seed?: number;
}
export interface Recommendation {
  status?: DataStatus;
  scenario: Scenario | null;
  summary: string;
  tradeoff: string;
  basis: string[];
}
export interface Comparison {
  id: string;
  createdAt: string;
  forecast: Forecast;
  settings: Settings;
  kpis: KPI[];
  costs: {
    name: string;
    Centralized: MetricValue;
    Decentralized: MetricValue;
  }[];
  recommendation: Recommendation | null;
}
export interface Assumption {
  parameter: string;
  value: string;
  unit: string;
  scenario: string;
  source: string;
  status: string;
}
export interface Historical {
  period: string;
  scope: string;
  monthly: { period: string; sales: number }[];
  regions: { name: string; units: number }[];
  products: { name: string; units: number }[];
}

export interface ForecastOptions {
  periods: string[];
  products: string[];
  regions: string[];
}
export interface User {
  id: string;
  name: string;
  email: string;
}
export interface DataSource {
  name: string;
  status: string;
}
export interface AssumptionsData {
  assumptions: Assumption[];
  sources: DataSource[];
}
