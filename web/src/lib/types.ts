// Mirrors the plugin's JSON (PascalCase; null fields are omitted by Jellyfin's serializer).

export type NodeType = 'movie' | 'tv';
export type NodeStatus = 'missing' | 'owned' | 'inProgress' | 'watched';

export interface RouteSummary {
  Id: string;
  Name: string;
  Description?: string;
  Count: number;
}

export interface Finale {
  Title: string;
  Tmdb?: number;
  Type: NodeType;
  ReleaseDate: string; // yyyy-mm-dd
  /** Curated TMDB image file for the background. */
  Backdrop?: string;
}

export interface PackSummary {
  Id: string;
  Name: string;
  Routes: RouteSummary[];
  Finale?: Finale;
}

export interface NodeState {
  Key: string;
  Title: string;
  Year: number;
  Type: NodeType;
  Group?: string;
  Seasons?: number[];
  Tmdb: number;
  Status: NodeStatus;
  ItemId?: string;
  Episodes?: { Watched: number; Owned: number };
  Art?: { Backdrop: boolean; Logo: boolean };
  /** Characters who first appear in this title (curated in the pack). */
  Introduces?: Character[];
}

export interface Character {
  Name: string;
  Actor: string;
  /** Present when the library has the actor's photo. */
  PersonId?: string;
  ActorSlug: string;
  /** Curated TMDB image file shown instead of the actor's headshot (e.g. in costume). */
  Image?: string;
}

export interface PathState {
  PackId: string;
  Route: RouteSummary;
  Nodes: NodeState[];
  Progress: { Total: number; Owned: number; Watched: number };
  NextUpKey?: string;
  Finale?: Finale;
  FinaleIntroduces?: Character[];
}

export interface PlaylistSyncResult {
  PlaylistId?: string;
  Name: string;
  ItemCount: number;
  Outcome: 'created' | 'updated' | 'nothingOwned';
}

export interface Session {
  token: string;
  userId?: string;
  userName?: string;
  source: 'jellyfin-app' | 'web-client' | 'saved' | 'quick-connect' | 'password';
}
