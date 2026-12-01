export interface PageResult<T> {
  pageItems: T[];
  start: number;
  end: number;
  total: number;
  totalPages: number;
}

export function paginate<T>(items: T[], page: number, pageSize: number): PageResult<T> {
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const clampedPage = Math.min(Math.max(1, page), totalPages);
  const startIndex = (clampedPage - 1) * pageSize;
  const pageItems = items.slice(startIndex, startIndex + pageSize);

  return {
    pageItems,
    start: pageItems.length === 0 ? 0 : startIndex + 1,
    end: pageItems.length === 0 ? 0 : startIndex + pageItems.length,
    total,
    totalPages,
  };
}
