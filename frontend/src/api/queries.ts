/** TanStack Query hooks for every resource the screens use. */

import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQueries,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { api, ApiError, request, upload } from "./http";
import type {
  BulkChanges,
  ArtistDetail,
  Distribution,
  DistributionBy,
  StatsSummary,
  ArtistSummary,
  DeleteCollectionOut,
  Event,
  Location,
  LookupResource,
  Me,
  MergeOut,
  Page,
  Photo,
  PinDetail,
  PinFilters,
  PinSummary,
  PinWrite,
  Ref,
  RestoreOut,
  SessionInfo,
  StorageUsage,
  Term,
  UsageOut,
  UUID,
} from "./types";

export const PAGE_SIZE = 48;

export const keys = {
  me: ["me"] as const,
  pins: ["pins"] as const,
  pinList: (f: PinFilters) => ["pins", "list", f] as const,
  pin: (id: UUID) => ["pins", "detail", id] as const,
  similar: (name: string, exclude?: UUID) => ["pins", "similar", name, exclude] as const,
  lookup: (r: LookupResource) => [r] as const,
  lookupSearch: (r: LookupResource, q: string) => [r, "search", q] as const,
  lookupOne: (r: LookupResource, id: UUID) => [r, "one", id] as const,
  usage: (r: string, id: UUID) => [r, "usage", id] as const,
  storage: ["storage", "usage"] as const,
};

// ---------- auth ----------

export function useMe() {
  return useQuery({
    queryKey: keys.me,
    queryFn: async (): Promise<Me | null> => {
      try {
        return await api.get<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    retry: false,
    staleTime: 5 * 60_000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) => api.post<void>("/auth/login", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.me }),
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<void>("/auth/logout"),
    onSettled: () => {
      qc.clear();
      qc.setQueryData(keys.me, null);
    },
  });
}

export function useSessions() {
  return useQuery({ queryKey: ["auth", "sessions"], queryFn: () => api.get<SessionInfo[]>("/auth/sessions") });
}

export function useRevokeSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: UUID) => api.delete(`/auth/sessions/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth", "sessions"] }),
  });
}

/** Signs out every other device; this one gets a fresh session cookie. */
export function useChangePassword() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api.post<void>("/auth/change-password", body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auth", "sessions"] }),
  });
}

// ---------- pins ----------

export function usePinList(filters: PinFilters) {
  return useInfiniteQuery({
    queryKey: keys.pinList(filters),
    queryFn: ({ pageParam, signal }) =>
      api.get<Page<PinSummary>>("/pins", { ...filters, page: pageParam, page_size: PAGE_SIZE }, signal),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.page_size < last.total ? last.page + 1 : undefined),
    placeholderData: keepPreviousData,
  });
}

export function usePin(id: UUID | undefined) {
  return useQuery({
    queryKey: keys.pin(id ?? ""),
    queryFn: () => api.get<PinDetail>(`/pins/${id}`),
    enabled: !!id,
  });
}

export function useSimilarPins(name: string, excludeId?: UUID) {
  const trimmed = name.trim();
  return useQuery({
    queryKey: keys.similar(trimmed, excludeId),
    queryFn: () => api.get<PinSummary[]>("/pins/similar", { name: trimmed, exclude_id: excludeId }),
    enabled: trimmed.length >= 3,
    staleTime: 30_000,
  });
}

function invalidatePins(qc: QueryClient) {
  return Promise.all([qc.invalidateQueries({ queryKey: keys.pins }), qc.invalidateQueries({ queryKey: ["stats"] })]);
}

export function useCreatePin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PinWrite) => api.post<PinDetail>("/pins", body),
    onSuccess: (pin) => {
      qc.setQueryData(keys.pin(pin.id), pin);
      return invalidatePins(qc);
    },
  });
}

export function useUpdatePin(id: UUID) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<PinWrite>) => api.patch<PinDetail>(`/pins/${id}`, body),
    onSuccess: (pin) => {
      qc.setQueryData(keys.pin(id), pin);
      return invalidatePins(qc);
    },
  });
}

export function useDeletePin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: UUID) => api.delete(`/pins/${id}`),
    onSuccess: (_d, id) => {
      qc.removeQueries({ queryKey: keys.pin(id) });
      return invalidatePins(qc);
    },
  });
}

// ---------- photos ----------

export function uploadPhoto(pinId: UUID, file: File, onProgress?: (f: number) => void, makePrimary = false) {
  const form = new FormData();
  form.append("file", file);
  if (makePrimary) form.append("make_primary", "true");
  return upload<Photo>(`/pins/${pinId}/photos`, form, onProgress);
}

export function usePhotoActions(pinId: UUID) {
  const qc = useQueryClient();
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: keys.pin(pinId) }), qc.invalidateQueries({ queryKey: keys.pins })]);
  return {
    setPrimary: useMutation({
      mutationFn: (photoId: UUID) => api.patch<Photo>(`/pins/${pinId}/photos/${photoId}`, { is_primary: true }),
      onSuccess: refresh,
    }),
    reorder: useMutation({
      mutationFn: (photoIds: UUID[]) => api.put<Photo[]>(`/pins/${pinId}/photos/order`, { photo_ids: photoIds }),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (photoId: UUID) => api.delete(`/pins/${pinId}/photos/${photoId}`),
      onSuccess: refresh,
    }),
    refresh,
  };
}

// ---------- lookups ----------

/** A lookup record reduced to what pickers and chips need. */
export interface Option {
  id: UUID;
  label: string;
  /** Extra info, e.g. an event's location so the form can pre-fill it. */
  event?: Event;
  location?: Location;
}

export function toOption(resource: LookupResource, item: Ref & Record<string, unknown>): Option {
  if (resource === "locations") {
    const loc = item as unknown as Location;
    return { id: loc.id, label: loc.city && loc.city !== loc.name ? `${loc.name} — ${loc.city}` : loc.name, location: loc };
  }
  if (resource === "events") {
    const ev = item as unknown as Event;
    return { id: ev.id, label: ev.name, event: ev };
  }
  return { id: item.id, label: item.name };
}

type LookupItem = Term | ArtistSummary | Location | Event;

async function searchLookup(resource: LookupResource, q: string, signal?: AbortSignal): Promise<Option[]> {
  const page = await api.get<Page<LookupItem>>(`/${resource}`, { q: q.trim() || undefined, page_size: 20 }, signal);
  return page.items.map((i) => toOption(resource, i as unknown as Ref & Record<string, unknown>));
}

export function useLookupSearch(resource: LookupResource, q: string, enabled = true) {
  return useQuery({
    queryKey: keys.lookupSearch(resource, q.trim().toLowerCase()),
    queryFn: ({ signal }) => searchLookup(resource, q, signal),
    enabled,
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });
}

async function fetchOne(resource: LookupResource, id: UUID): Promise<Option> {
  const item = await api.get<Ref & Record<string, unknown>>(`/${resource}/${id}`);
  return toOption(resource, item);
}

/** Name for an id shown in a filter chip (e.g. an artist id from the URL). */
export function useLookupOne(resource: LookupResource, id: UUID) {
  return useQuery({
    queryKey: keys.lookupOne(resource, id),
    queryFn: () => fetchOne(resource, id),
    staleTime: 5 * 60_000,
  });
}

/** Options (with names) for a list of ids, e.g. to pre-fill a picker from the URL. */
export function useLookupOptions(resource: LookupResource, ids: UUID[]): Option[] {
  const results = useQueries({
    queries: ids.map((id) => ({
      queryKey: keys.lookupOne(resource, id),
      queryFn: () => fetchOne(resource, id),
      staleTime: 5 * 60_000,
    })),
  });
  return ids.map((id, i) => results[i]?.data ?? { id, label: "…" });
}

export function useCategories() {
  return useQuery({
    queryKey: keys.lookup("categories"),
    queryFn: () => api.get<Page<Term>>("/categories", { page_size: 500 }).then((p) => p.items),
    staleTime: 60_000,
  });
}

/** Inline creation from a picker. A 409 name_taken resolves to the existing record. */
export function useCreateLookup(resource: LookupResource) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (name: string): Promise<Option> => {
      try {
        const created = await api.post<Ref & Record<string, unknown>>(`/${resource}`, { name });
        return toOption(resource, created);
      } catch (e) {
        if (e instanceof ApiError && e.code === "name_taken" && e.body.existing) {
          return { id: e.body.existing.id, label: e.body.existing.name ?? name };
        }
        throw e;
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [resource] }),
  });
}

export function useUsage(resource: string, id: UUID, enabled: boolean) {
  return useQuery({
    queryKey: keys.usage(resource, id),
    queryFn: () => api.get<UsageOut>(`/${resource}/${id}/usage`),
    enabled,
  });
}

// ---------- data operations ----------

export function useStorageUsage() {
  return useQuery({ queryKey: keys.storage, queryFn: () => api.get<StorageUsage>("/storage/usage") });
}

/** Uploads a backup and replaces the collection. Progress covers the upload; the server then works. */
export function useRestore() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, onProgress }: { file: File; onProgress?: (fraction: number) => void }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("confirm", "REPLACE");
      return upload<RestoreOut>("/restore", form, onProgress);
    },
    onSuccess: () => qc.invalidateQueries(), // everything changed
  });
}

export function useDeleteCollection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => request<DeleteCollectionOut>("DELETE", "/collection", { body: { confirm: "DELETE" } }),
    onSuccess: () => qc.invalidateQueries(),
  });
}

// ---------- management screens ----------

export type ManagedResource = LookupResource;

/** Whole list for a management screen (collections are small: hundreds at most). */
export function useLookupList<T>(resource: ManagedResource, q: string, sort: string) {
  return useQuery({
    queryKey: [resource, "list", q.trim().toLowerCase(), sort] as const,
    queryFn: ({ signal }) =>
      api.get<Page<T>>(`/${resource}`, { q: q.trim() || undefined, sort, page_size: 500 }, signal),
    placeholderData: keepPreviousData,
  });
}

/** Names changed here appear on pins too, so pin queries are refreshed as well. */
function useInvalidateLookup(resource: ManagedResource) {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: [resource] }),
      qc.invalidateQueries({ queryKey: keys.pins }),
      qc.invalidateQueries({ queryKey: ["stats"] }),
    ]);
}

export function useSaveLookup<T>(resource: ManagedResource) {
  const invalidate = useInvalidateLookup(resource);
  return useMutation({
    mutationFn: ({ id, body }: { id?: UUID; body: Record<string, unknown> }) =>
      id ? api.patch<T>(`/${resource}/${id}`, body) : api.post<T>(`/${resource}`, body),
    onSuccess: invalidate,
  });
}

export function useDeleteLookup(resource: ManagedResource) {
  const invalidate = useInvalidateLookup(resource);
  return useMutation({
    mutationFn: (id: UUID) => api.delete(`/${resource}/${id}`),
    onSuccess: invalidate,
  });
}

export function useMergeLookup<T>(resource: "categories" | "themes" | "artists") {
  const invalidate = useInvalidateLookup(resource);
  return useMutation({
    mutationFn: ({ id, intoId }: { id: UUID; intoId: UUID }) =>
      api.post<MergeOut<T>>(`/${resource}/${id}/merge`, { into_id: intoId }),
    onSuccess: invalidate,
  });
}

export function useArtist(id: UUID | undefined) {
  return useQuery({
    queryKey: ["artists", "detail", id],
    queryFn: () => api.get<ArtistDetail>(`/artists/${id}`),
    enabled: !!id,
  });
}

export function useSetArtistLinks(id: UUID) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (links: { label: string; url: string }[]) => api.put(`/artists/${id}/links`, links),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["artists"] }),
  });
}

export function useCountries() {
  return useQuery({
    queryKey: ["locations", "countries"],
    queryFn: () => api.get<string[]>("/locations/countries"),
    staleTime: 5 * 60_000,
  });
}

// ---------- dashboard ----------

export function useStatsSummary() {
  return useQuery({ queryKey: ["stats", "summary"], queryFn: () => api.get<StatsSummary>("/stats/summary") });
}

export function useDistribution(by: DistributionBy, limit = 8) {
  return useQuery({
    queryKey: ["stats", "distribution", by, limit],
    queryFn: () => api.get<Distribution>("/stats/distribution", { by, limit }),
  });
}

// ---------- bulk selection ----------

/** Ids of every pin matching the gallery filters (first 500), for "select all". */
export function fetchMatchingIds(filters: PinFilters) {
  return api.get<{ ids: UUID[]; total: number }>("/pins/ids", { ...filters });
}

export function useBulkUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ pinIds, changes }: { pinIds: UUID[]; changes: BulkChanges }) =>
      api.post<{ updated: number }>("/pins/bulk-update", { pin_ids: pinIds, changes }),
    // Lookup pin counts change too (artists, categories, themes…).
    onSuccess: () => qc.invalidateQueries(),
  });
}
