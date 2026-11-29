import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import type { Comparison, Filters, Forecast } from "../types";
import { researchComparison as projectResearchComparison } from "./researchEvaluation";
import type { ResearchAdvisoryResponse } from "./api";
import { forecastService, simulationService } from "./api";
import {
  getRevisedForecastScenarios,
  type RevisedForecastCatalog,
} from "./revisedForecast";
export function useResource<T>(
  fetcher: () => Promise<T>,
  dependencies: unknown[] = [],
) {
  const [data, setData] = useState<T>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setData(undefined);
    fetcher()
      .then((v) => {
        if (active) setData(v);
      })
      .catch((e) => {
        if (active)
          setError(e instanceof Error ? e.message : "Unable to load data.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [...dependencies, version]);
  return { data, loading, error, retry: () => setVersion((v) => v + 1) };
}
function useAnalysis() {
  const catalog = useResource(() => forecastService.options());
  const [filters, setFilters] = useState<Filters>({
    period: "",
    product: "",
    region: "",
  });
  useEffect(() => {
    if (!catalog.data) return;
    const options = catalog.data;
    setFilters((previous) => ({
      period: options.periods.includes(previous.period)
        ? previous.period
        : options.periods[0] || "",
      product: options.products.includes(previous.product)
        ? previous.product
        : options.products[0] || "",
      region: options.regions.includes(previous.region)
        ? previous.region
        : options.regions[0] || "",
    }));
  }, [catalog.data]);
  const selected = Boolean(filters.period && filters.product && filters.region);
  const query = useResource<Forecast | null>(
    () => (selected ? forecastService.get(filters) : Promise.resolve(null)),
    [filters],
  );
  const forecast = {
    ...query,
    loading: catalog.loading || query.loading,
    error: catalog.error || query.error,
    retry: () => {
      if (catalog.error) catalog.retry();
      else query.retry();
    },
  };
  const latest = useResource(() => simulationService.latest());
  const [completed, setComparison] = useState<Comparison | null>(null);
  return {
    filters,
    setFilters,
    catalog,
    forecast,
    comparison: completed ?? latest.data ?? null,
    setComparison,
    comparisonLoading: !completed && latest.loading,
    comparisonError: completed ? "" : latest.error,
    retryComparison: latest.retry,
  };
}
type Resource<T> = {
  data?: T;
  loading: boolean;
  error: string;
  retry: () => void;
};

type AnalysisContextValue = ReturnType<typeof useAnalysis> & {
  revisedForecast: Resource<RevisedForecastCatalog>;
  researchAdvisory: Resource<ResearchAdvisoryResponse>;
  researchComparison: Comparison | null;
};

const Context = createContext<AnalysisContextValue | null>(null);
export function AnalysisProvider({ children }: { children: ReactNode }) {
  const state = useAnalysis();
  const researchAdvisory = useResource(() => simulationService.advisory());
  const researchComparison = researchAdvisory.data ? projectResearchComparison(researchAdvisory.data) : null;
  const revisedForecast = useResource(() => getRevisedForecastScenarios());
  return (
    <Context.Provider
      value={{
        ...state,
        revisedForecast,
        researchAdvisory,
        researchComparison,
      }}
    >
      {children}
    </Context.Provider>
  );
}
export function useAnalysisContext() {
  const value = useContext(Context);
  if (!value) throw new Error("AnalysisProvider required");
  return value;
}
