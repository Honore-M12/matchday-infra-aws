"""Test du critère de fin : la même place visée par plusieurs requêtes
simultanées ne doit être réservée qu'une seule fois.

Usage : python tests/double_booking.py [URL_DE_L_API]
Prérequis : API et base démarrées, base fraîchement initialisée.
"""

import sys
import threading
from collections import Counter

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
SEAT_ID = 1          # la même place pour tout le monde
CONCURRENT = 30      # nombre de requêtes lancées en même temps
USER_IDS = [2, 3, 4, 5, 6]   # utilisateurs de test du jeu de données

results = []
lock = threading.Lock()
barrier = threading.Barrier(CONCURRENT)


def worker(i: int) -> None:
    with httpx.Client(base_url=BASE, timeout=30) as client:
        barrier.wait()  # tout le monde part exactement en même temps
        try:
            r = client.post(
                "/reservations",
                json={"seat_id": SEAT_ID, "user_id": USER_IDS[i % len(USER_IDS)]},
            )
            outcome = (r.status_code, r.json())
        except Exception as exc:  # erreur réseau ou réponse illisible
            outcome = (0, {"error": repr(exc)})
        with lock:
            results.append(outcome)


def check(label: str, ok: bool) -> bool:
    print(("OK    " if ok else "ECHEC ") + label)
    return ok


threads = [threading.Thread(target=worker, args=(i,)) for i in range(CONCURRENT)]
for t in threads:
    t.start()
for t in threads:
    t.join()

codes = Counter(code for code, _ in results)
print(f"réponses : {dict(codes)}")
success = True
success &= check("exactement 1 réservation créée (201)", codes.get(201, 0) == 1)
success &= check(f"les {CONCURRENT - 1} autres refusées (409)", codes.get(409, 0) == CONCURRENT - 1)

# Confirmer la réservation gagnante, puis tenter de la confirmer une seconde fois.
winners = [body for code, body in results if code == 201]
if not winners:
    print("RESULTAT : ECHEC (aucune réservation créée, l'API répond-elle ?)")
    sys.exit(1)
winner = winners[0]
with httpx.Client(base_url=BASE, timeout=30) as client:
    r1 = client.post(f"/reservations/{winner['id']}/confirm")
    success &= check("confirmation : billet émis (201)", r1.status_code == 201)
    r2 = client.post(f"/reservations/{winner['id']}/confirm")
    success &= check("seconde confirmation refusée (409)", r2.status_code == 409)
    code = r1.json()["code"]
    r3 = client.get(f"/tickets/{code}")
    success &= check("le billet est consultable (200)", r3.status_code == 200)
    seats = client.get("/matches/1/seats").json()["seats"]
    sold = [s for s in seats if s["id"] == SEAT_ID][0]["status"]
    success &= check("la place est marquée vendue", sold == "sold")

print("RESULTAT : " + ("SUCCES" if success else "ECHEC"))
sys.exit(0 if success else 1)
