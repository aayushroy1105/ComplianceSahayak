const statusOf = (error: Error) => (error as Error & {status?: number}).status;

export function researchError(error: unknown) {
  if (!(error instanceof Error)) return 'Research request failed.';
  const status = statusOf(error);
  if (status === 401 || status === 403) return `Authorization failed (HTTP ${status}). ${error.message}`;
  if (status === 404) return `Release, record or source unavailable (HTTP 404). ${error.message}`;
  if (status === 409 || status === 410) return `Research request blocked (HTTP ${status}). ${error.message}`;
  return error.message;
}

export function isCorpusFailure(error: unknown) {
  return error instanceof Error && (/^CORPUS_(INTEGRITY_FAILURE|RELEASE_)/.test(error.message)
    || statusOf(error) === 410);
}
