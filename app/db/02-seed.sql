-- Données de test (dev uniquement).

INSERT INTO matches (home_team, away_team, stadium, kickoff_at, sale_open) VALUES
    ('Wydad AC', 'Raja CA',  'Stade Mohammed V',  now() + interval '14 days', true),
    ('AS FAR',   'FUS Rabat', 'Stade Prince Moulay Abdellah', now() + interval '21 days', true),
    ('Maghreb Fès', 'Hassania Agadir', 'Complexe sportif de Fès', now() + interval '30 days', false);

-- 4 sections x 5 rangées x 10 places = 200 places par match.
-- Le prix dépend de la section.
INSERT INTO seats (match_id, section, row_number, seat_number, price_mad)
SELECT
    m.id,
    s.section,
    r.row_number,
    n.seat_number,
    s.price_mad
FROM matches m
CROSS JOIN (VALUES ('A', 250.00), ('B', 180.00), ('C', 120.00), ('D', 80.00)) AS s(section, price_mad)
CROSS JOIN generate_series(1, 5)  AS r(row_number)
CROSS JOIN generate_series(1, 10) AS n(seat_number);

INSERT INTO users (email, full_name, is_admin) VALUES
    ('admin@example.com',  'Admin Test',  true),
    ('user1@example.com',  'Utilisateur 1', false),
    ('user2@example.com',  'Utilisateur 2', false),
    ('user3@example.com',  'Utilisateur 3', false),
    ('user4@example.com',  'Utilisateur 4', false),
    ('user5@example.com',  'Utilisateur 5', false);
