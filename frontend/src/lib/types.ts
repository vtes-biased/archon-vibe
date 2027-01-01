// Hand-synchronized with backend/src/models.py.

export type DataLevel = "public" | "member" | "full";

export type Role =
  | "IC" // Inner Circle (app admins)
  | "NC" // National Coordinator
  | "Prince"
  | "Ethics"
  | "PTC" // Playtest Coordinator
  | "PT" // Playtester
  | "Rulemonger"
  | "Judge"
  | "Sheriff"
  | "DEV"; // Developer (can register OAuth clients)


export type CommunityLinkType = "discord" | "telegram" | "whatsapp" | "forum" | "facebook" | "website" | "twitch" | "youtube" | "reddit" | "instagram" | "blog" | "spotify" | "x" | "bluesky" | "other";

// Placement and media come from engine/src/community.rs — read them at runtime
// via getCommunityLinkReference() in #lib/engine.ts.
export type LinkPlacement = "community" | "content" | "personal";
export type LinkMedia = "read" | "watch";

export type LinkModeration = "hidden" | "global";

export interface CommunityLink {
  type: CommunityLinkType;
  url: string;
  label: string;
  thumbnail?: string | null;
  languages?: string[]; // ISO 639-1 codes; content links only
  countries?: string[]; // ISO 3166-1 alpha-2 codes; empty = worldwide/online for community links
  pinned_countries?: string[]; // ISO 3166-1 alpha-2 codes where this link is nationally pinned
  moderation?: LinkModeration | null;
  placement?: LinkPlacement | null; // absent = the type's default, see linkPlacement() in #lib/engine.ts
  unreachable_since?: string | null;
}

export type SanctionLevel = "caution" | "warning" | "standings_adjustment" | "disqualification" | "suspension" | "probation";

export type SanctionCategory =
  | "procedural_error"
  | "tournament_error"
  | "unsportsmanlike_conduct";

// Category/subcategory vocabulary mirrors engine/src/sanctions.rs, which owns the Judges-Guide
// tables — read them at runtime via getSanctionReference() in #lib/engine.ts.
export type SanctionSubcategory =
  // Procedural Errors
  | "missed_mandatory_effect"
  | "card_access_error"
  | "game_rule_violation"
  | "failure_to_maintain_game_state"
  // Tournament Errors
  | "illegal_decklist"
  | "illegal_main_deck_legal_decklist"
  | "illegal_main_deck_no_decklist"
  | "outside_assistance"
  | "slow_play"
  | "limited_procedure_violation"
  | "public_info_miscommunication"
  | "obscuring_game_state"
  | "marked_cards"
  | "insufficient_shuffling"
  // Unsportsmanlike Conduct
  | "minor"
  | "major"
  | "aggressive_behaviour"
  | "bribery_and_wagering"
  | "theft_of_tournament_material"
  | "stalling"
  | "cheating"
  | "fraud"
  | "collusion"
  | "health_and_safety_disruption"
  | "rage_quitting"
  | "failure_to_play_to_win";

export interface BaseObject {
  uid: string; // UUID v7
  modified: string; // ISO datetime string
  deleted_at?: string | null;
}

export interface User extends BaseObject {
  name: string;
  country: string | null; // ISO 3166-1 alpha-2 country code
  vekn_id?: string | null;
  city?: string | null;
  city_geoname_id?: number | null;
  state?: string | null;
  nickname?: string | null;
  roles: Role[];

  avatar_path?: string | null; // Server-stored compressed image path
  // promo_uid → computed remaining copies. Server-written (promo recompute);
  // full projection only — reaches the holder (own profile) and officials.
  promo_stock?: Record<string, number>;

  // Contact info (visible based on role-based access rules)
  contact_email?: string | null;
  contact_discord?: string | null;
  discord_id?: string | null; // Discord numeric user ID (from linked account)
  contact_phone?: string | null;
  phone_is_whatsapp?: boolean;

  // Linked GitHub account (full projection only) — attributes feedback issues.
  github_login?: string | null;
  github_id?: string | null;

  community_links?: CommunityLink[];

  coopted_by?: string | null; // user_uid of Prince/NC/IC who granted VEKN ID
  coopted_at?: string | null;

  // Deceased status (set/cleared by IC or same-country NC). Not a soft-delete:
  // history/ratings preserved. Member projection carries deceased_at only.
  deceased_at?: string | null;
  deceased_by_uid?: string | null; // full projection only
  anonymized_at?: string | null;
  anonymized_by_uid?: string | null;

  // VEKN prefix (for Prince/NC users, extracted from princeid/coordinatorid)
  vekn_prefix?: string | null;

  // Owner-only, only visible via /auth/me
  calendar_token?: string | null;
  agenda_hidden?: string[] | null;
  agenda_added?: string[] | null;

  // Embedded rating data (merged from separate Rating objects)
  constructed_online?: CategoryRating | null;
  constructed_offline?: CategoryRating | null;
  limited_online?: CategoryRating | null;
  limited_offline?: CategoryRating | null;
  wins?: string[]; // All-time IRL tournament UIDs won (HoF convention: online excluded)
}

export interface Sanction extends BaseObject {
  user_uid: string;
  issued_by_uid: string;
  tournament_uid: string | null; // If tournament-related
  level: SanctionLevel;
  category: SanctionCategory;
  subcategory?: SanctionSubcategory | null;
  round_number?: number | null; // Which round the sanction applies to (0-indexed)
  description: string;
  issued_at: string;
  expires_at: string | null; // For suspensions/probation (null = permanent)
  lifted_at: string | null;
  lifted_by_uid: string | null;
}

export type LeagueKind = "League" | "Meta-League";
export type LeagueStandingsMode = "RTP" | "Score" | "GP";

export interface League extends BaseObject {
  name: string;
  kind: LeagueKind;
  standings_mode: LeagueStandingsMode;
  best_n?: number | null; // absent on rows synced before the field existed
  format: string | null; // TournamentFormat value or null = any
  country: string | null; // null = worldwide
  start: string | null; // calendar date YYYY-MM-DD
  finish: string | null; // YYYY-MM-DD, last day inclusive; null = ongoing
  description: string;
  organizers_uids?: string[]; // absent at public level
  parent_uid: string | null; // FK → leagues (child of meta-league)
  // Same-country Princes may attach their own tournaments (attach-only).
  // Optional: rows synced before the field existed lack it (treat as false).
  open_to_country_princes?: boolean;
  final?: LeagueFinal | null; // absent on rows synced before the field existed
}

export interface LeagueFinalSeat {
  player_uid: string;
  result: Score | null;
}

export interface LeagueFinal {
  seed_order: string[];
  seating: LeagueFinalSeat[];
  winner: string | null;
}

export type PromoKind = "card" | "pack" | "other";

/** Server-computed inventory aggregate for one holder (promo ledger). */
export interface PromoHolding {
  assigned: number;
  remaining: number;
}

export interface Promo extends BaseObject {
  name: string;
  kind: PromoKind;
  description: string;
  release_date: string | null;
  // Retirement flag — retired promos stay synced so historical rows resolve; UI filters.
  active: boolean;
  // Distribution gating (UX-only, organizer picker filter): empty = unrestricted.
  allowed_ranks: TournamentRank[];
  league_uids: string[];
  image_path: string | null;
  // holder_uid → aggregate; present only in the full projection (officials).
  holdings?: Record<string, PromoHolding>;
}

export type PromoLedgerKind = "intake" | "assignment" | "distribution";

/** One promo inventory movement. REST-read (not synced): officials see all
 * rows, everyone else only rows they are party to. */
export interface PromoLedgerEntry {
  uid: string;
  kind: PromoLedgerKind;
  promo_uid: string;
  qty: number; // negative = compensating correction
  from_uid: string;
  to_uid: string | null;
  note: string;
  happened_at: string;
  created_by: string;
  created_at: string;
}

export type TournamentState = "Planned" | "Registration" | "Waiting" | "Playing" | "Finished";
export type TournamentFormat = "Standard" | "V5" | "Limited" | "Storyline";
export type TournamentRank = "" | "National Championship" | "Continental Championship";
export type OnlinePlatform = "JOL" | "Lackey" | "Succubus Club" | "Unsanctioned";
export type StandingsMode = "Private" | "Cutoff" | "Top 10" | "Public";
export type DeckListsMode = "Winner" | "Finalists" | "All";

export interface TimerState {
  started_at: string | null;     // ISO datetime
  elapsed_before_pause: number;  // seconds
  paused: boolean;
}
export interface Announcement {
  id: string;            // uuid7 hex — dedup/dismissal key
  body: string;
  created_at: string;    // ISO datetime
  author_uid: string;
  author_name: string;
}
export type PlayerState = "Registered" | "Checked-in" | "Playing" | "Completed" | "Finished" | "Disqualified";
export type PaymentStatus = "Pending" | "Paid" | "Refunded" | "Cancelled";
export type TableState = "Finished" | "In Progress" | "Invalid" | "Cancelled";

export interface Score {
  gw: number;
  vp: number;
  tp: number;
}

export interface Player {
  user_uid: string | null;
  state: PlayerState;
  payment_status: PaymentStatus;
  toss: number;
  result: Score;
  finalist: boolean;
  display_name?: string | null; // Discord guild nickname (per-tournament)
  non_competing?: boolean; // proxy: non-competing official stood in; excluded from rank/RTP/finals
  missing_decklist?: boolean;
  waitlisted?: boolean; // signed up past max_players: barred from check-in until an organizer promotes
}

export interface Standing {
  user_uid: string;
  gw: number;
  vp: number;
  tp: number;
  toss: number;
  finalist: boolean;
  disqualified?: boolean;
  non_competing?: boolean;
  withdrawn?: boolean;
}

export type RafflePool = "AllPlayers" | "NonFinalists" | "GameWinners" | "NoGameWin" | "NoVictoryPoint";

export interface RaffleDraw {
  label: string;
  pool: RafflePool;
  winners: string[];
  // Optional promo-catalog prize; display-only
  prize_promo_uid?: string | null;
}

export interface PromoDistribution {
  promo_uid: string;
  qty: number;
}

export interface Seat {
  player_uid: string;
  result: Score;
  judge_uid: string;
}

export interface ScoreOverride {
  judge_uid: string;
  comment: string;
}

export interface Table {
  seating: Seat[];
  state: TableState;
  override: ScoreOverride | null;
  organized_by?: string; // user_uid of the player who self-organized this round (#274)
}

export interface FinalsTable extends Table {
  seed_order: string[];
}

export type AttributionKind = "Anonymous" | "Owner" | "Member" | "Archive";

export interface DeckAttribution {
  kind: AttributionKind;
  vekn_id: string;
  name: string;
}

export interface Room {
  name: string;
  count: number;
}

export type TwdaOutcome = "submitted" | "skipped" | "failed";

export interface TwdaStatus {
  outcome: TwdaOutcome;
  reason: string; // skip reason code, or `step[:http-status]` when failed
  pr_url: string;
  at: string | null;
}

/** Fields are optional based on the data level (public/member/full — see backend access_levels.py).
 * Decks are separate DeckObject entities, not embedded here. */
export interface Tournament extends BaseObject {
  name: string;
  format: TournamentFormat;
  rank: TournamentRank;
  online: boolean;
  platform?: OnlinePlatform | null;
  start: string | null;
  finish: string | null;
  timezone: string;
  country: string | null;
  city?: string | null;
  city_geoname_id?: number | null;
  league_uid?: string | null;
  state: TournamentState;
  banner_path?: string | null;  // versioned hero / og:image URL (public)

  // Config fields (member+)
  organizers_uids?: string[];
  venue?: string;
  venue_url?: string;
  address?: string;
  map_url?: string;
  registration_url?: string;
  proxies?: boolean;
  multideck?: boolean;
  decklist_required?: boolean;
  description?: string;
  standings_mode?: StandingsMode;
  decklists_mode?: DeckListsMode;
  max_rounds?: number;
  max_players?: number; // soft registration cap (0 = none): warn-only, never blocks
  open_rounds?: boolean; // non-VEKN house format: per-player cap, not ranked
  self_organized_rounds?: boolean; // open-rounds: let registered players seat their own pod (#274)
  table_rooms?: Room[];
  first_table_number?: number;
  continue_room_numbering?: boolean;

  // Full data (varies by level)
  external_ids?: Record<string, string>;
  event_code?: string;
  // Last TWDA auto-submission outcome (organizer projection only)
  twda_status?: TwdaStatus | null;
  checkin_code?: string;
  players?: Player[];
  rounds?: Table[][];
  finals?: FinalsTable | null;
  winner?: string;
  standings?: Standing[];
  // Externally attested field size for a row with no roster of its own; 0 = none.
  reported_player_count?: number;
  raffles?: RaffleDraw[];
  // Promo distribution report (organizer-entered, replace-whole-list, member-visible)
  promos_distributed?: PromoDistribution[];
  promo_stock_source_uid?: string;
  offline_mode?: boolean;
  offline_device_id?: string;
  offline_user_uid?: string;
  offline_since?: string | null;

  // Timer (online-only)
  round_time?: number;
  finals_time?: number;
  timer?: TimerState;
  table_extra_time?: Record<string, number>;  // table_idx → extra seconds
  announcements?: Announcement[];  // live organizer broadcasts (online-only)
}

/** Player added during offline mode, pending reconciliation with server. */
export interface OfflinePlayer {
  temp_uid: string;   // Client-generated UUID
  name: string;
  vekn_id?: string;
  email?: string;
}

// Standalone deck object (synced separately from tournament)
export interface DeckObject extends BaseObject {
  tournament_uid: string;
  // Absent below full level on non-finalist and anonymous finalist decks: the
  // boundary withholds it, so anything keyed by owner must fall back to deck.uid.
  user_uid?: string;
  round: number | null;
  name: string;
  comments: string;
  report?: string;
  cards: Record<string, number>;
  attribution: DeckAttribution;
  public: boolean;
  winner: boolean;
  finalist: boolean;
  private?: boolean;
  views?: DeckView[];
}

export interface DeckView {
  user_uid: string;
  round: number;
}

export type RatingCategory = "constructed_online" | "constructed_offline" | "limited_online" | "limited_offline";

export interface TournamentRatingEntry {
  tournament_uid: string;
  tournament_name: string;
  date: string; // ISO date
  player_count: number;
  rank: TournamentRank;
  vp: number;
  gw: number;
  finalist_position: number; // 0=none, 1=winner, 2=runner-up
  points: number;
  position?: number; // final placement; absent on rows written before the backfill
}

export interface CategoryRating {
  total: number;
  tournaments: TournamentRatingEntry[];
}

export interface VtesCard {
  id: number;
  /** Bare name, for display (group/advanced shown as separate badges). */
  printed_name: string;
  /** Minimal disambiguator (bare for most; later groups/advanced suffixed); text export. */
  unique_name: string;
  /** Always group/advanced suffixed. */
  full_name: string;
  img: string;
  kind: 'crypt' | 'library';
  types: string[];
  disciplines: string[];
  clan: string;
  group: string;
  capacity: number;
  adv: boolean;
  banned: string;
  sets: string[];
  name_variants: string[];
}

export type Continent = "AF" | "AN" | "AS" | "EU" | "NA" | "OC" | "SA";

export interface Country {
  iso_code: string;    // ISO-3166 2-letter code
  iso3: string;        // ISO-3166 3-letter code
  name: string;
  capital: string;
  continent: string;   // Continent code
}

export interface City {
  geoname_id: number;
  name: string;
  ascii_name: string;
  country_code: string;
  latitude: number;
  longitude: number;
  population: number;
}
