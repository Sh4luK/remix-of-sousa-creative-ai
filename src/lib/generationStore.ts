import { api, authedImageUrl } from "@/lib/api";

export interface GeneratedImage {
  id: string;
  imageUrl: string;
  prompt: string;
  productName: string;
  category: string;
  style: string;
  format: string;
  createdAt: string;
  favorite: boolean;
}

// imageUrl da API é protegido (Bearer). Resolve para object URL utilizável em <img>.
async function resolveImage(item: GeneratedImage): Promise<GeneratedImage> {
  try {
    return { ...item, imageUrl: await authedImageUrl(item.imageUrl) };
  } catch {
    return item;
  }
}

export interface LibraryQuery {
  after?: GeneratedImage; // último item da página anterior
  favorite?: boolean;
  q?: string;
  limit?: number;
}

export const LIBRARY_PAGE_SIZE = 20;

export async function getLibrary({ after, favorite, q, limit = LIBRARY_PAGE_SIZE }: LibraryQuery = {}): Promise<GeneratedImage[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  // Cursor composto (createdAt|id): desempata itens com o mesmo timestamp.
  if (after) params.set("cursor", `${after.createdAt}|${after.id}`);
  if (favorite) params.set("favorite", "1");
  if (q?.trim()) params.set("q", q.trim());
  const rows = await api.get<GeneratedImage[]>(`/generations/?${params}`);
  return Promise.all(rows.map(resolveImage));
}

export async function toggleFavorite(id: string, next?: boolean): Promise<void> {
  await api.patch(`/generations/${id}/`, { favorite: next ?? true });
}

export async function deleteFromLibrary(id: string): Promise<void> {
  await api.del(`/generations/${id}/`);
}
