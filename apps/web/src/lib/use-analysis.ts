import { useCallback, useEffect, useRef, useState } from "react";

import { api, formatApiError } from "@/lib/api-client";
import type { AnalysisResultDTO, AnalysisRunCreateDTO } from "@/types/api";

interface UseAnalysisResult {
  analysis: AnalysisResultDTO | null;
  loading: boolean;
  error: string | null;
  createAnalysis: (request: AnalysisRunCreateDTO) => Promise<AnalysisResultDTO | null>;
  loadAnalysis: (analysisId: string) => Promise<AnalysisResultDTO | null>;
  reset: () => void;
}

export function useAnalysis(): UseAnalysisResult {
  const [analysis, setAnalysis] = useState<AnalysisResultDTO | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      controllerRef.current?.abort();
    };
  }, []);

  const reset = useCallback(() => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setAnalysis(null);
    setError(null);
    setLoading(false);
  }, []);

  const requestAnalysis = useCallback(async (load: (signal: AbortSignal) => Promise<AnalysisResultDTO>) => {
    controllerRef.current?.abort();

    const controller = new AbortController();
    controllerRef.current = controller;

    setLoading(true);
    setError(null);
    setAnalysis(null);

    try {
      const result = await load(controller.signal);

      if (!mountedRef.current || controller.signal.aborted) return null;

      setAnalysis(result);
      return result;
    } catch (cause) {
      if (controller.signal.aborted || !mountedRef.current) return null;

      setError(formatApiError(cause));
      return null;
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        if (mountedRef.current) setLoading(false);
      }
    }
  }, []);

  const createAnalysis = useCallback((request: AnalysisRunCreateDTO) =>
    requestAnalysis((signal) => api.createAnalysis(request, { signal })), [requestAnalysis]);
  const loadAnalysis = useCallback((id: string) =>
    requestAnalysis((signal) => api.getAnalysis(id, { signal })), [requestAnalysis]);
  return { analysis, loading, error, createAnalysis, loadAnalysis, reset };
}
