"""API de la billetterie : 7 endpoints.

Le point clé : la réservation d'une place se fait dans une transaction qui
verrouille la ligne de la place (SELECT ... FOR UPDATE). Deux requêtes
simultanées sur la même place passent l'une après l'autre : la seconde voit
que la place est déjà prise et reçoit une erreur 409.
"""

import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

import psycopg
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from psycopg import errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

# --- Configuration (variables d'environnement, jamais en dur en production) ---
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://billetterie:dev_only_password@127.0.0.1:5433/billetterie",
)
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "dev_admin_token")
RESERVATION_MINUTES = int(os.environ.get("RESERVATION_MINUTES", "5"))
EXPIRY_JOB_SECONDS = int(os.environ.get("EXPIRY_JOB_SECONDS", "15"))
POOL_MAX_SIZE = int(os.environ.get("POOL_MAX_SIZE", "20"))
# Origines autorisées à appeler l'API depuis un navigateur (développement local :
# le front est servi sur le port 8080). En production, Nginx sert le front et l'API
# sur la même adresse : on laisse alors la variable vide, pas de CORS nécessaire.
CORS_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "CORS_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080"
    ).split(",")
    if o.strip()
]

log = logging.getLogger("billetterie")
logging.basicConfig(level=logging.INFO)

pool: Optional[ConnectionPool] = None


# --- Tâche planifiée : libère les réservations expirées ---
RELEASE_EXPIRED_SQL = """
WITH expired AS (
    UPDATE reservations
       SET status = 'expired'
     WHERE status = 'active' AND expires_at < now()
 RETURNING seat_id
)
UPDATE seats SET status = 'free'
 WHERE id IN (SELECT seat_id FROM expired) AND status = 'reserved'
"""


def release_expired() -> int:
    with pool.connection() as conn:
        cur = conn.execute(RELEASE_EXPIRED_SQL)
        return cur.rowcount


def expiry_loop(stop: threading.Event) -> None:
    while not stop.wait(EXPIRY_JOB_SECONDS):
        try:
            freed = release_expired()
            if freed:
                log.info("places libérées après expiration : %s", freed)
        except Exception:  # la tâche ne doit jamais mourir
            log.exception("échec de la libération des réservations expirées")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = ConnectionPool(
        DATABASE_URL,
        min_size=2,
        max_size=POOL_MAX_SIZE,
        kwargs={"row_factory": dict_row},
        open=True,
    )
    stop = threading.Event()
    worker = threading.Thread(target=expiry_loop, args=(stop,), daemon=True)
    worker.start()
    yield
    stop.set()
    pool.close()


app = FastAPI(title="Billetterie matchs", lifespan=lifespan)

if CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["content-type", "x-admin-token"],
    )


# --- Modèles de données ---
class ReservationIn(BaseModel):
    seat_id: int
    user_id: int


class MatchIn(BaseModel):
    home_team: str = Field(min_length=1)
    away_team: str = Field(min_length=1)
    stadium: str = Field(min_length=1)
    kickoff_at: datetime
    sale_open: bool = True
    # prix par section ; 5 rangées de 10 places par section
    sections: dict[str, float] = Field(
        default={"A": 250.0, "B": 180.0, "C": 120.0, "D": 80.0}
    )


# --- 1. Santé : utilisé par le health check du load balancer ---
@app.get("/health")
def health():
    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception:
        raise HTTPException(status_code=503, detail="base de données injoignable")
    return {"status": "ok"}


# --- 2. Liste des matchs avec le nombre de places libres ---
@app.get("/matches")
def list_matches():
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT m.id, m.home_team, m.away_team, m.stadium, m.kickoff_at,
                   m.sale_open,
                   count(s.id) FILTER (WHERE s.status = 'free') AS free_seats,
                   count(s.id) AS total_seats
              FROM matches m
         LEFT JOIN seats s ON s.match_id = m.id
          GROUP BY m.id
          ORDER BY m.kickoff_at
            """
        ).fetchall()
    return rows


# --- 3. Plan du stade : état de chaque place ---
@app.get("/matches/{match_id}/seats")
def list_seats(match_id: int):
    with pool.connection() as conn:
        match = conn.execute(
            "SELECT id, sale_open FROM matches WHERE id = %s", (match_id,)
        ).fetchone()
        if match is None:
            raise HTTPException(status_code=404, detail="match introuvable")
        seats = conn.execute(
            """
            SELECT id, section, row_number, seat_number, price_mad, status
              FROM seats WHERE match_id = %s
             ORDER BY section, row_number, seat_number
            """,
            (match_id,),
        ).fetchall()
    return {"match_id": match_id, "sale_open": match["sale_open"], "seats": seats}


# --- 4. Réservation d'une place pendant quelques minutes ---
@app.post("/reservations", status_code=201)
def create_reservation(body: ReservationIn):
    with pool.connection() as conn:
        with conn.transaction():
            # Verrou sur la ligne de la place : une seule requête à la fois.
            seat = conn.execute(
                """
                SELECT s.id, s.status, m.sale_open
                  FROM seats s JOIN matches m ON m.id = s.match_id
                 WHERE s.id = %s
                   FOR UPDATE OF s
                """,
                (body.seat_id,),
            ).fetchone()
            if seat is None:
                raise HTTPException(status_code=404, detail="place introuvable")
            if not seat["sale_open"]:
                raise HTTPException(status_code=409, detail="vente non ouverte")
            if seat["status"] != "free":
                raise HTTPException(status_code=409, detail="place déjà prise")

            try:
                reservation = conn.execute(
                    """
                    INSERT INTO reservations (seat_id, user_id, expires_at)
                    VALUES (%s, %s, now() + make_interval(mins => %s))
                    RETURNING id, seat_id, user_id, status, expires_at
                    """,
                    (body.seat_id, body.user_id, RESERVATION_MINUTES),
                ).fetchone()
            except errors.ForeignKeyViolation:
                raise HTTPException(status_code=404, detail="utilisateur introuvable")

            conn.execute(
                "UPDATE seats SET status = 'reserved' WHERE id = %s", (body.seat_id,)
            )
    return reservation


# --- 5. Paiement simulé : la réservation devient un billet ---
@app.post("/reservations/{reservation_id}/confirm", status_code=201)
def confirm_reservation(reservation_id: int):
    expired_now = False
    ticket = None
    with pool.connection() as conn:
        with conn.transaction():
            res = conn.execute(
                """
                SELECT id, seat_id, user_id, status, expires_at,
                       expires_at < now() AS is_expired
                  FROM reservations WHERE id = %s FOR UPDATE
                """,
                (reservation_id,),
            ).fetchone()
            if res is None:
                raise HTTPException(status_code=404, detail="réservation introuvable")
            if res["status"] == "confirmed":
                raise HTTPException(status_code=409, detail="déjà confirmée")
            if res["status"] == "expired":
                # La place a déjà été libérée (et peut appartenir à quelqu'un
                # d'autre) : on n'y touche pas.
                raise HTTPException(status_code=410, detail="réservation expirée")

            if res["is_expired"]:
                # Réservation active mais périmée : on libère la place tout de
                # suite plutôt que d'attendre la tâche planifiée. L'erreur est
                # levée APRÈS la transaction, sinon la libération serait annulée.
                conn.execute(
                    "UPDATE reservations SET status = 'expired' WHERE id = %s",
                    (reservation_id,),
                )
                conn.execute(
                    "UPDATE seats SET status = 'free' WHERE id = %s AND status = 'reserved'",
                    (res["seat_id"],),
                )
                expired_now = True
            else:
                code = "TKT-" + secrets.token_hex(6).upper()
                try:
                    ticket = conn.execute(
                        """
                        INSERT INTO tickets (code, seat_id, user_id, reservation_id)
                        VALUES (%s, %s, %s, %s)
                        RETURNING code, seat_id, user_id, issued_at
                        """,
                        (code, res["seat_id"], res["user_id"], reservation_id),
                    ).fetchone()
                except errors.UniqueViolation:
                    # filet de sécurité : la base refuse un doublon même en cas de bug
                    raise HTTPException(status_code=409, detail="place déjà vendue")

                conn.execute(
                    "UPDATE reservations SET status = 'confirmed' WHERE id = %s",
                    (reservation_id,),
                )
                conn.execute(
                    "UPDATE seats SET status = 'sold' WHERE id = %s", (res["seat_id"],)
                )
    if expired_now:
        raise HTTPException(status_code=410, detail="réservation expirée")
    return ticket


# --- 6. Affichage d'un billet ---
@app.get("/tickets/{code}")
def get_ticket(code: str):
    with pool.connection() as conn:
        ticket = conn.execute(
            """
            SELECT t.code, t.issued_at, u.full_name,
                   s.section, s.row_number, s.seat_number, s.price_mad,
                   m.home_team, m.away_team, m.stadium, m.kickoff_at
              FROM tickets t
              JOIN users u   ON u.id = t.user_id
              JOIN seats s   ON s.id = t.seat_id
              JOIN matches m ON m.id = s.match_id
             WHERE t.code = %s
            """,
            (code,),
        ).fetchone()
    if ticket is None:
        raise HTTPException(status_code=404, detail="billet introuvable")
    return ticket


# --- 7. Administration : créer un match et ouvrir la vente ---
@app.post("/admin/matches", status_code=201)
def create_match(body: MatchIn, x_admin_token: Optional[str] = Header(default=None)):
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(status_code=401, detail="accès administrateur requis")
    names = list(body.sections.keys())
    prices = [body.sections[n] for n in names]
    with pool.connection() as conn:
        with conn.transaction():
            match = conn.execute(
                """
                INSERT INTO matches (home_team, away_team, stadium, kickoff_at, sale_open)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, home_team, away_team, stadium, kickoff_at, sale_open
                """,
                (body.home_team, body.away_team, body.stadium, body.kickoff_at,
                 body.sale_open),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO seats (match_id, section, row_number, seat_number, price_mad)
                SELECT %s, s.section, r, n, s.price
                  FROM unnest(%s::text[], %s::numeric[]) AS s(section, price)
                 CROSS JOIN generate_series(1, 5) AS r
                 CROSS JOIN generate_series(1, 10) AS n
                """,
                (match["id"], names, prices),
            )
    return match
