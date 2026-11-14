-- Schéma de la billetterie : 5 tables.
-- Les contraintes sont le filet de sécurité : même un bug de code
-- ne doit pas pouvoir vendre une place deux fois.

CREATE TYPE seat_status AS ENUM ('free', 'reserved', 'sold');

CREATE TABLE matches (
    id          SERIAL PRIMARY KEY,
    home_team   TEXT        NOT NULL,
    away_team   TEXT        NOT NULL,
    stadium     TEXT        NOT NULL,
    kickoff_at  TIMESTAMPTZ NOT NULL,
    sale_open   BOOLEAN     NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE seats (
    id           SERIAL PRIMARY KEY,
    match_id     INT          NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    section      TEXT         NOT NULL,
    row_number   INT          NOT NULL,
    seat_number  INT          NOT NULL,
    price_mad    NUMERIC(8,2) NOT NULL CHECK (price_mad > 0),
    status       seat_status  NOT NULL DEFAULT 'free',
    -- une même place physique n'existe qu'une fois par match
    UNIQUE (match_id, section, row_number, seat_number)
);

CREATE INDEX seats_match_status_idx ON seats (match_id, status);

CREATE TABLE users (
    id          SERIAL PRIMARY KEY,
    email       TEXT        NOT NULL UNIQUE,
    full_name   TEXT        NOT NULL,
    is_admin    BOOLEAN     NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE reservations (
    id          SERIAL PRIMARY KEY,
    seat_id     INT         NOT NULL REFERENCES seats(id),
    user_id     INT         NOT NULL REFERENCES users(id),
    status      TEXT        NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'confirmed', 'expired')),
    expires_at  TIMESTAMPTZ NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Une place ne peut avoir qu'une seule réservation active à la fois.
CREATE UNIQUE INDEX one_active_reservation_per_seat
    ON reservations (seat_id) WHERE status = 'active';

-- Sert à la tâche planifiée qui libère les réservations expirées.
CREATE INDEX reservations_active_expiry_idx
    ON reservations (expires_at) WHERE status = 'active';

CREATE TABLE tickets (
    id              SERIAL PRIMARY KEY,
    code            TEXT        NOT NULL UNIQUE,
    -- UNIQUE sur seat_id : filet de sécurité, une place = un seul billet.
    seat_id         INT         NOT NULL UNIQUE REFERENCES seats(id),
    user_id         INT         NOT NULL REFERENCES users(id),
    reservation_id  INT         NOT NULL UNIQUE REFERENCES reservations(id),
    issued_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
