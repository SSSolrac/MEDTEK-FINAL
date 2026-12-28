import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useLocation } from "react-router-dom";
import type { Comparison, Filters, Forecast } from "../types";
import { researchComparison as projectResearchComparison } from "./researchEvaluation";
import type {
  ResearchAdvisoryResponse,
  ResearchAdvisorySummary,
} from "./api";
import { forecastService, simulationService } from "./api";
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
  const { pathname } = useLocation();
  const needsCatalog = ["/", "/forecast", "/data-management"].includes(pathname);
  const needsDefaultForecast = pathname === "/forecast";
  const needsPortfolio = ["/", "/data-management"].includes(pathname);
  const includePortfolioHistory = pathname === "/";
  const needsComparison = [
    "/simulation",
    "/comparison",
    "/decision",
    "/data-management",
  ].includes(pathname);
  const needsDetailForecast = pathname === "/forecast";
  const catalog = useResource(() =>
    needsCatalog
      ? forecastService.options(needsDefaultForecast)
      : Promise.resolve({ periods: [], products: [], regions: [] }),
    [needsCatalog, needsDefaultForecast],
  );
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
        : options.periods.at(-1) || "",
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
    () =>
      needsDetailForecast && selected
        ? catalog.data?.defaultForecast &&
          Object.entries(catalog.data.defaultForecast.filters).every(
            ([key, value]) => filters[key as keyof Filters] === value,
          )
          ? Promise.resolve(catalog.data.defaultForecast)
          : forecastService.get(filters)
        : Promise.resolve(null),
    [filters, needsDetailForecast, catalog.data],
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
  const latest = useResource(() =>
    needsComparison ? simulationService.latest() : Promise.resolve(null),
    [needsComparison],
  );
  const portfolioQuery = useResource<Forecast | null>(
    () =>
      needsPortfolio && catalog.data?.periods[0]
        ? forecastService.get(
            {
              period: catalog.data.periods[0],
              product: "All Products",
              region: "All Regions",
            },
            includePortfolioHistory,
          )
        : Promise.resolve(null),
    [catalog.data, needsPortfolio, includePortfolioHistory],
  );
  const portfolioForecast = {
    ...portfolioQuery,
    loading: catalog.loading || portfolioQuery.loading,
    error: catalog.error || portfolioQuery.error,
    retry: () => catalog.error ? catalog.retry() : portfolioQuery.retry(),
  };
  const [completed, setComparison] = useState<Comparison | null>(null);
  return {
    filters,
    setFilters,
    catalog,
    forecast,
    portfolioForecast,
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
  researchAdvisory: Resource<ResearchAdvisoryResponse | null>;
  overviewAdvisory: Resource<ResearchAdvisorySummary | null>;
  researchComparison: Comparison | null;
};

const Context = createContext<AnalysisContextValue | null>(null);
export function AnalysisProvider({ children }: { children: ReactNode }) {
  const state = useAnalysis();
  const { pathname } = useLocation();
  const researchEnabled = ["/simulation", "/comparison", "/decision", "/models", "/data-management"].includes(pathname);
  const researchAdvisory = useResource(() =>
    researchEnabled
      ? simulationService.advisory()
      : Promise.resolve(null),
    [researchEnabled],
  );
  const overviewAdvisory = useResource(() =>
    pathname === "/"
      ? simulationService.advisorySummary()
      : Promise.resolve(null),
    [pathname === "/"],
  );
  useEffect(() => {
    if (
      pathname !== "/" ||
      state.catalog.loading ||
      state.portfolioForecast.loading ||
      overviewAdvisory.loading
    ) {
      return;
    }

    let cancelled = false;
    let timer: number | undefined;
    let idleHandle: number | undefined;
    const idleWindow = window as Window & {
      requestIdleCallback?: (
        callback: () => void,
        options?: { timeout: number },
      ) => number;
      cancelIdleCallback?: (handle: number) => void;
    };
    const prefetchLatestRun = () => {
      if (cancelled || document.visibilityState !== "visible") return;
      // This is the existing lightweight, read-only saved-run summary. The
      // service's bounded authenticated cache deduplicates it with navigation.
      void simulationService.latest().catch(() => undefined);
    };

    if (idleWindow.requestIdleCallback) {
      idleHandle = idleWindow.requestIdleCallback(prefetchLatestRun, {
        timeout: 1500,
      });
    } else {
      timer = window.setTimeout(prefetchLatestRun, 350);
    }

    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
      if (idleHandle !== undefined)
        idleWindow.cancelIdleCallback?.(idleHandle);
    };
  }, [
    pathname,
    state.catalog.loading,
    state.portfolioForecast.loading,
    overviewAdvisory.loading,
  ]);
  const researchComparison = researchAdvisory.data ? projectResearchComparison(researchAdvisory.data) : null;
  return (
    <Context.Provider
      value={{
        ...state,
        researchAdvisory,
        overviewAdvisory,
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
