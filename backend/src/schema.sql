-- Database schema for archon. Applied by db.init_db() on every startup.
--
-- Idempotent by construction: re-running changes nothing. Executed as a
-- single multi-statement script (no parameters), which PostgreSQL parses
-- server-side — including the $$-quoted plpgsql bodies — so no client-side
-- statement splitting is needed.

-- Trigger function to auto-update modified timestamp
CREATE OR REPLACE FUNCTION update_modified_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.modified = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Auth methods table
CREATE TABLE IF NOT EXISTS auth_methods (
    uid TEXT PRIMARY KEY,
    modified TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_auth_methods_modified
ON auth_methods(modified);
-- Index on user_uid for efficient lookups
CREATE INDEX IF NOT EXISTS idx_auth_methods_user_uid
ON auth_methods((data->>'user_uid'));
-- Unique constraint on method_type + identifier (e.g., only one email per address)
CREATE UNIQUE INDEX IF NOT EXISTS idx_auth_methods_type_identifier
ON auth_methods((data->>'method_type'), (data->>'identifier'));
CREATE INDEX IF NOT EXISTS idx_auth_methods_discord_email
ON auth_methods(LOWER(data->>'email'))
WHERE data->>'method_type' = 'discord';
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'auth_methods_email_identifier_lower'
    ) THEN
        ALTER TABLE auth_methods ADD CONSTRAINT auth_methods_email_identifier_lower
        CHECK (data->>'method_type' <> 'email'
               OR data->>'identifier' = LOWER(data->>'identifier'));
    ELSIF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'auth_methods_email_identifier_lower' AND NOT convalidated
    ) THEN
        ALTER TABLE auth_methods VALIDATE CONSTRAINT auth_methods_email_identifier_lower;
    END IF;
END $$;
DROP TRIGGER IF EXISTS auth_methods_modified_trigger ON auth_methods;
CREATE TRIGGER auth_methods_modified_trigger
BEFORE INSERT OR UPDATE ON auth_methods
FOR EACH ROW
EXECUTE FUNCTION update_modified_column();

-- Avatars table - binary storage for user profile images
CREATE TABLE IF NOT EXISTS avatars (
    user_uid TEXT PRIMARY KEY,
    data BYTEA NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'image/webp',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Community-link preview images, keyed by a hash of the link's site, not its
-- owner: one site has one owner, and a moved link keeps its image.
CREATE TABLE IF NOT EXISTS link_thumbnails (
    key TEXT PRIMARY KEY,
    data BYTEA NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'image/webp',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Banners table - binary storage for per-tournament hero / social-share images.
-- Like avatars: a large binary blob served over HTTP, kept out of the synced
-- objects table (the small banner_path string rides the Tournament object).
CREATE TABLE IF NOT EXISTS banners (
    tournament_uid TEXT PRIMARY KEY,
    data BYTEA NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'image/webp',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Promo ledger - inventory movements for promotional material. Source of truth
-- for the server-computed stock aggregates (Promo.holdings / User.promo_stock);
-- deliberately NOT a synced object type: officials-only, online-only back-office
-- read via REST (the sanctioned offline-first carve-out). Rows are
-- append-mostly; corrections are compensating rows (negative qty), never edits.
CREATE TABLE IF NOT EXISTS promo_ledger (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL,       -- 'intake' (BCP -> from) | 'assignment' (from -> to) | 'distribution' (from -> out)
    promo_uid TEXT NOT NULL,
    qty INTEGER NOT NULL,     -- negative = compensating correction
    from_uid TEXT NOT NULL,   -- holder the stock moves from (for intake: the receiving holder)
    to_uid TEXT,              -- assignment target; NULL for intake/distribution
    note TEXT NOT NULL DEFAULT '',
    happened_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT NOT NULL, -- actor who entered the row
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Promo images - binary storage for promo card art (IC-uploaded). Like
-- avatars/banners: the blob stays out of the synced objects table (a versioned
-- image_path string rides the Promo object). Served unauthenticated so the
-- service worker can cache it for offline display (raffle winner, picker).
CREATE TABLE IF NOT EXISTS promo_images (
    promo_uid TEXT PRIMARY KEY,
    data BYTEA NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'image/webp',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- OAuth clients
CREATE TABLE IF NOT EXISTS oauth_clients (
    uid TEXT PRIMARY KEY,
    modified TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data JSONB NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_oauth_clients_client_id
ON oauth_clients((data->>'client_id'));
DROP TRIGGER IF EXISTS oauth_clients_modified_trigger ON oauth_clients;
CREATE TRIGGER oauth_clients_modified_trigger
BEFORE INSERT OR UPDATE ON oauth_clients
FOR EACH ROW
EXECUTE FUNCTION update_modified_column();

-- OAuth authorization codes
CREATE TABLE IF NOT EXISTS oauth_authorization_codes (
    uid TEXT PRIMARY KEY,
    modified TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oauth_codes_code
ON oauth_authorization_codes((data->>'code'));
DROP TRIGGER IF EXISTS oauth_codes_modified_trigger ON oauth_authorization_codes;
CREATE TRIGGER oauth_codes_modified_trigger
BEFORE INSERT OR UPDATE ON oauth_authorization_codes
FOR EACH ROW
EXECUTE FUNCTION update_modified_column();

-- OAuth tokens
CREATE TABLE IF NOT EXISTS oauth_tokens (
    uid TEXT PRIMARY KEY,
    modified TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oauth_tokens_jti
ON oauth_tokens((data->>'token_jti'));
CREATE INDEX IF NOT EXISTS idx_oauth_tokens_client_user
ON oauth_tokens((data->>'client_id'), (data->>'user_uid'));
DROP TRIGGER IF EXISTS oauth_tokens_modified_trigger ON oauth_tokens;
CREATE TRIGGER oauth_tokens_modified_trigger
BEFORE INSERT OR UPDATE ON oauth_tokens
FOR EACH ROW
EXECUTE FUNCTION update_modified_column();

-- OAuth consents
CREATE TABLE IF NOT EXISTS oauth_consents (
    uid TEXT PRIMARY KEY,
    modified TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data JSONB NOT NULL
);
DROP INDEX IF EXISTS idx_oauth_consents_user_client;
CREATE UNIQUE INDEX IF NOT EXISTS idx_oauth_consents_user_client_tournament
ON oauth_consents((data->>'user_uid'), (data->>'client_id'), (data->>'tournament_uid'))
NULLS NOT DISTINCT;
DROP TRIGGER IF EXISTS oauth_consents_modified_trigger ON oauth_consents;
CREATE TRIGGER oauth_consents_modified_trigger
BEFORE INSERT OR UPDATE ON oauth_consents
FOR EACH ROW
EXECUTE FUNCTION update_modified_column();

-- Transient tokens table (auth challenges, magic links, discord state, etc.)
CREATE TABLE IF NOT EXISTS transient_tokens (
    key TEXT PRIMARY KEY,
    data JSONB NOT NULL,
    expires_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_transient_tokens_expires
ON transient_tokens(expires_at);

-- Web Push subscriptions (server-side send credentials; never synced — see #314).
-- Like avatars/banners/oauth_*, a side table kept OUT of the synced objects table:
-- these are push endpoints the backend SENDS to, not user-visible display data, so
-- the public/member/full projection pipeline buys nothing and would leak push keys.
-- One row per (browser, endpoint); a user may hold many across devices. Rows are
-- pruned on 404/410 at send time and on owner hard-delete (purge_deleted_objects).
CREATE TABLE IF NOT EXISTS push_subscriptions (
    endpoint TEXT PRIMARY KEY,
    user_uid TEXT NOT NULL,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL,
    ua TEXT,
    locale TEXT NOT NULL DEFAULT 'en',  -- browser locale; payload bodies render per-row
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Idempotent for a dev DB that created the table before locale existed.
ALTER TABLE push_subscriptions ADD COLUMN IF NOT EXISTS locale TEXT NOT NULL DEFAULT 'en';
CREATE INDEX IF NOT EXISTS idx_push_subscriptions_user_uid
ON push_subscriptions(user_uid);

-- ---------------------------------------------------------------
-- Unified objects table (users, tournaments, sanctions, leagues, etc.)
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS objects (
    uid TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    modified_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP,
    "public" JSONB,
    "member" JSONB,
    "full" JSONB NOT NULL,
    -- Fourth projection, for third-party API consumers only: never broadcast
    -- over SSE and never served by /snapshot, which derives its level from
    -- DataLevel. NULL = invisible to the API.
    "api" JSONB,
    -- calendar_token: per-user secret for the personal .ics feed.
    -- It CANNOT live in public/member/full because all three
    -- projections are broadcast over SSE (the "full" overlay reaches
    -- the owner AND IC / same-country NC/Prince). It is therefore
    -- more private than the most-private projection and gets its own
    -- column, never serialized into any JSONB level. save_object
    -- COALESCEs it (NULL writes preserve), so RMW keeps it; clearing
    -- goes through clear_owner_columns().
    calendar_token TEXT,
    -- A member's agenda overrides, private for the same reason as the token.
    agenda_hidden TEXT[],
    agenda_added TEXT[]
);
-- Migrate existing deployments to the dedicated column (see above).
ALTER TABLE objects ADD COLUMN IF NOT EXISTS calendar_token TEXT;
ALTER TABLE objects ADD COLUMN IF NOT EXISTS agenda_hidden TEXT[];
ALTER TABLE objects ADD COLUMN IF NOT EXISTS agenda_added TEXT[];
ALTER TABLE objects ADD COLUMN IF NOT EXISTS "api" JSONB;
ALTER TABLE objects
    ALTER COLUMN "public" SET STORAGE MAIN,
    ALTER COLUMN "member" SET STORAGE MAIN,
    ALTER COLUMN "api" SET STORAGE MAIN,
    ALTER COLUMN "full" SET STORAGE MAIN;
-- Composite index for SSE catch-up queries (type + modified_at + uid)
CREATE INDEX IF NOT EXISTS idx_objects_type_modified
ON objects(type, modified_at, uid);
-- Type filter for non-deleted objects
CREATE INDEX IF NOT EXISTS idx_objects_type
ON objects(type) WHERE deleted_at IS NULL;

-- The public API's stream order: uid is a uuid7, so DESC is newest-created
-- first, and unlike modified_at it never moves a row mid-read.
CREATE INDEX IF NOT EXISTS idx_objects_type_uid
ON objects(type, uid);
-- User-specific lookups
CREATE UNIQUE INDEX IF NOT EXISTS idx_objects_user_vekn_id
ON objects(("full"->>'vekn_id'))
WHERE type = 'user' AND "full"->>'vekn_id' IS NOT NULL AND "full"->>'vekn_id' != '';
CREATE INDEX IF NOT EXISTS idx_objects_user_contact_email
ON objects(LOWER("full"->>'contact_email'))
WHERE type = 'user';
DROP INDEX IF EXISTS idx_objects_user_calendar_token;
CREATE INDEX IF NOT EXISTS idx_objects_user_calendar_token_column
ON objects(calendar_token)
WHERE type = 'user' AND calendar_token IS NOT NULL;
-- Tournament VEKN external ID lookup
CREATE INDEX IF NOT EXISTS idx_objects_tournament_vekn
ON objects(("full"->'external_ids'->>'vekn'))
WHERE type = 'tournament' AND "full"->'external_ids'->>'vekn' IS NOT NULL;
-- The legacy /tournament/<uid>/display.html redirect.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_archon
ON objects(("full"->'external_ids'->>'archon'))
WHERE type = 'tournament' AND "full"->'external_ids'->>'archon' IS NOT NULL;
-- The short event code, resolved case-insensitively (archive slugs are lower,
-- minted codes upper). Spans soft-deleted rows: a code is never reissued.
CREATE UNIQUE INDEX IF NOT EXISTS idx_objects_tournament_event_code
ON objects(lower("full"->>'event_code'))
WHERE type = 'tournament' AND coalesce("full"->>'event_code', '') <> '';
-- The TWDA reconstruction, resolving every archive entry on each run.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_twda
ON objects(("full"->'external_ids'->>'twda'))
WHERE type = 'tournament' AND "full"->'external_ids'->>'twda' IS NOT NULL;
-- Its twin, so the OR over both keys can BitmapOr.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_twda_entry
ON objects(("full"->'external_ids'->>'twda_entry'))
WHERE type = 'tournament' AND "full"->'external_ids'->>'twda_entry' IS NOT NULL;
-- Hall of Fame recompute, on every finish, winner-deck write and merge.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_winner
ON objects(("full"->>'winner'))
WHERE type = 'tournament' AND "full"->>'winner' <> '';
-- The personal-overlay organizer lookup, on every member reconnect.
-- jsonb_path_ops supports @> but not `?`, hence @>.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_organizers
ON objects USING GIN (("full"->'organizers_uids') jsonb_path_ops)
WHERE type = 'tournament';
-- The league page's event count.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_league
ON objects(("full"->>'league_uid'))
WHERE type = 'tournament';
-- The NC overlay on every reconnect, and the public API's country streams in uid order.
DROP INDEX IF EXISTS idx_objects_user_country;
DROP INDEX IF EXISTS idx_objects_tournament_country;
CREATE INDEX IF NOT EXISTS idx_objects_user_country_uid
ON objects(("full"->>'country'), uid)
WHERE type = 'user';
CREATE INDEX IF NOT EXISTS idx_objects_tournament_country_uid
ON objects(("full"->>'country'), uid)
WHERE type = 'tournament';
-- The public API's tournament date window.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_start
ON objects(("full"->>'start'))
WHERE type = 'tournament';
-- The public API's rating-category streams, each category carried by a fraction of members.
CREATE INDEX IF NOT EXISTS idx_objects_user_constructed_online
ON objects(uid)
WHERE type = 'user' AND "full"->'constructed_online'->>'total' IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_objects_user_constructed_offline
ON objects(uid)
WHERE type = 'user' AND "full"->'constructed_offline'->>'total' IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_objects_user_limited_online
ON objects(uid)
WHERE type = 'user' AND "full"->'limited_online'->>'total' IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_objects_user_limited_offline
ON objects(uid)
WHERE type = 'user' AND "full"->'limited_offline'->>'total' IS NOT NULL;
-- The public API's community-links stream and the one-owner-per-site check on
-- every link add: a handful of members carry any.
CREATE INDEX IF NOT EXISTS idx_objects_user_community_links
ON objects(uid)
WHERE type = 'user' AND "full"->'community_links' <> '[]'::jsonb;
-- Lets the planner price the indexes above: a partial index's expression gets no statistics.
CREATE STATISTICS IF NOT EXISTS objects_api_filter_stats
ON ("full"->>'country'), ("full"->>'start'),
("full"->'constructed_online'->>'total'), ("full"->'constructed_offline'->>'total'),
("full"->'limited_online'->>'total'), ("full"->'limited_offline'->>'total'),
("full"->'community_links') FROM objects;
-- A merge re-pointing the members the absorbed account co-opted.
CREATE INDEX IF NOT EXISTS idx_objects_user_coopted_by
ON objects(("full"->>'coopted_by'))
WHERE type = 'user';
-- The next free VEKN id, walked in order under the allocation lock.
CREATE INDEX IF NOT EXISTS idx_objects_user_vekn_id_int
ON objects((("full"->>'vekn_id')::integer))
WHERE type = 'user' AND "full"->>'vekn_id' ~ '^[0-9]{1,9}$';
-- The calendar feed's coming events.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_upcoming
ON objects(("full"->>'start'))
WHERE type = 'tournament' AND deleted_at IS NULL AND "full"->>'state' <> 'Finished';
-- Lets the planner price the index above: without it, most tournaments look unfinished.
CREATE STATISTICS IF NOT EXISTS objects_state_stats
ON ("full"->>'state') FROM objects;
-- The rating window and the personal feed's recent results, by finish date.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_finished
ON objects((COALESCE("full"->>'finish', "full"->>'start', "full"->>'modified')))
WHERE type = 'tournament' AND deleted_at IS NULL AND "full"->>'state' = 'Finished';
-- The promo stock recompute.
CREATE INDEX IF NOT EXISTS idx_objects_tournament_promos
ON objects(uid)
WHERE type = 'tournament' AND deleted_at IS NULL
  AND jsonb_array_length(coalesce("full"->'promos_distributed', '[]'::jsonb)) > 0;
CREATE INDEX IF NOT EXISTS idx_objects_user_promo_stock
ON objects USING GIN (("full"->'promo_stock'))
WHERE type = 'user';
-- Deck lookups by tournament and user
CREATE INDEX IF NOT EXISTS idx_objects_deck_tournament
ON objects(("full"->>'tournament_uid'))
WHERE type = 'deck';
CREATE INDEX IF NOT EXISTS idx_objects_deck_user
ON objects(("full"->>'user_uid'))
WHERE type = 'deck';
-- Sanction lookup by user
CREATE INDEX IF NOT EXISTS idx_objects_sanction_user
ON objects(("full"->>'user_uid'))
WHERE type = 'sanction';
-- Sanction lookup by tournament
CREATE INDEX IF NOT EXISTS idx_objects_sanction_tournament
ON objects(("full"->>'tournament_uid'))
WHERE type = 'sanction';
-- Trigger function for objects table (uses modified_at, not modified)
CREATE OR REPLACE FUNCTION update_objects_modified_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.modified_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS objects_modified_trigger ON objects;
CREATE TRIGGER objects_modified_trigger
BEFORE INSERT OR UPDATE ON objects
FOR EACH ROW
EXECUTE FUNCTION update_objects_modified_at();


-- NDA records - playtest NDA requests and signature evidence (sealed PDF or
-- uploaded scan).
CREATE TABLE IF NOT EXISTS nda_records (
    uid TEXT PRIMARY KEY,
    user_uid TEXT NOT NULL,
    status TEXT NOT NULL,
    document_version INTEGER,
    document_sha256 TEXT,
    signer_name TEXT,
    signer_email TEXT,
    signer_address TEXT,
    signer_phone TEXT,
    requested_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    signed_at TIMESTAMPTZ,
    pdf BYTEA,
    content_type TEXT
);
CREATE INDEX IF NOT EXISTS idx_nda_records_user_uid
ON nda_records(user_uid);
-- One open request at a time; signing flips it to 'signed' in place.
CREATE UNIQUE INDEX IF NOT EXISTS idx_nda_records_pending
ON nda_records(user_uid)
WHERE status = 'pending';
