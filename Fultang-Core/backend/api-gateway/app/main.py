import logging
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Request, Response, HTTPException, Depends
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.auth.jwt_handler import decode_token, create_access_token, create_refresh_token
from app.tenant.resolver import (
    TenantInactiveError,
    TenantNotFoundError,
    TenantResolutionError,
    TenantResolver,
)
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional

logger = logging.getLogger("api-gateway")

class LoginCredentials(BaseModel):
    email: Optional[str] = Field(default=None, example="admin@fultang.local")
    username: Optional[str] = Field(default=None, example="admin-user")
    password: str = Field(..., example="adminpass")

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict

class RefreshRequest(BaseModel):
    refresh_token: str

class TokenRefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="""
    ## Fultang API Gateway
    
    Cette passerelle est le point d'entrée unique pour l'écosystème Fultang.
    Elle gère :
    * **L'Authentification Centralisée** (JWT)
    * **Le Routage Microservices** :
      - `/personnel/**` → Service Personnel
      - `/medical/**` → Medical Monitoring
      - `/infrastructure/**` → Gestion Infrastructures
      - `/tenants/**` → Tenant Management (Phase 1 — Tenant Registry)
    * **Le Rate Limiting** pour la sécurité
    
    ### Documentation des services
    - [Service Personnel](/personnel/docs/)
    - [Medical Monitoring](/medical/docs/)
    - [Gestion Infrastructures](/infrastructure/docs/)
    - [Comptabilité Financière](/compta-financiere/docs/)
    - [Comptabilité Matière](/compta-matiere/docs/)
    """,
    version="1.0.0",
    contact={
        "name": "Équipe de Développement Fultang",
        "email": "dev@fultang.local",
    }
)

# Rate Limiter setup
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared HTTP client for proxying.
#
# Timeout explicite (httpx défaut = 5s sur les 4 phases connect/write/
# read/pool si non précisé) : trop court pour certaines opérations
# légitimement longues relayées telles quelles — notamment
# POST /tenants/{id}/provision/ (Cycle de vie du tenant, Phase 2), qui
# provisionne jusqu'à 5 bases de données PLATEFORME séquentiellement
# (CREATE DATABASE + migrate par service) côté tenant-service avant de
# répondre. Un timeout de connexion court (le service est soit joignable,
# soit non, en quelques secondes) combiné à un timeout de lecture long
# laisse le temps à ces opérations lentes de se terminer sans pénaliser
# la détection rapide d'un service réellement injoignable.
client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=120.0))

# Résolution hostname → tenant (Phase 2.1). Le Tenant Service reste la
# seule source de vérité — voir app/tenant/resolver.py.
tenant_resolver = TenantResolver(
    client,
    settings.SERVICE_TENANT_URL,
    settings.TENANT_ROOT_DOMAIN,
    settings.TENANT_SERVICE_INTERNAL_TOKEN,
    settings.TENANT_PAR_DEFAUT,
)


@app.get("/", response_class=HTMLResponse, tags=["Hub"])
async def root_hub():
    """
    Page d'accueil de la Gateway (Dashboard Développeur).
    Rend une interface premium pour accéder aux spécifications Swagger de chaque microservice.
    """
    html_content = """<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Fultang Developer Gateway Hub</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;800&family=Plus+Jakarta+Sans:wght@300;400;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-color: #080710;
            --card-bg: rgba(255, 255, 255, 0.03);
            --card-border: rgba(255, 255, 255, 0.08);
            --primary: #8a2be2;
            --primary-glow: rgba(138, 43, 226, 0.4);
            --success: #00ffcc;
            --success-glow: rgba(0, 255, 204, 0.3);
            --error: #ff4a5a;
            --text-main: #f5f5f7;
            --text-muted: #86868b;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: 'Plus Jakarta Sans', sans-serif;
            background-color: var(--bg-color);
            color: var(--text-main);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            align-items: center;
            overflow-x: hidden;
            background-image: 
                radial-gradient(circle at 10% 20%, rgba(138, 43, 226, 0.15) 0%, transparent 40%),
                radial-gradient(circle at 90% 80%, rgba(0, 255, 204, 0.1) 0%, transparent 40%);
        }

        header {
            text-align: center;
            margin: 60px 20px 40px;
            max-width: 800px;
        }

        h1 {
            font-family: 'Outfit', sans-serif;
            font-size: 3.2rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            background: linear-gradient(135deg, #ffffff 30%, #a25df2 70%, #00ffcc 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 16px;
        }

        .subtitle {
            font-size: 1.15rem;
            color: var(--text-muted);
            line-height: 1.6;
            font-weight: 300;
        }

        .container {
            max-width: 1200px;
            width: 100%;
            padding: 0 24px;
            margin-bottom: 80px;
        }

        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 24px;
        }

        .card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 24px;
            padding: 32px;
            backdrop-filter: blur(20px);
            -webkit-backdrop-filter: blur(20px);
            transition: all 0.4s cubic-bezier(0.16, 1, 0.3, 1);
            position: relative;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }

        .card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: linear-gradient(130deg, transparent 40%, rgba(255, 255, 255, 0.03) 60%, transparent 80%);
            transform: translateX(-100%);
            transition: transform 0.6s ease;
        }

        .card:hover {
            transform: translateY(-6px);
            border-color: rgba(138, 43, 226, 0.3);
            box-shadow: 0 20px 40px rgba(0, 0, 0, 0.5), 0 0 25px rgba(138, 43, 226, 0.1);
        }

        .card:hover::before {
            transform: translateX(100%);
        }

        .card-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 24px;
        }

        .service-title {
            font-family: 'Outfit', sans-serif;
            font-size: 1.45rem;
            font-weight: 600;
            color: #ffffff;
            margin-bottom: 6px;
        }

        .service-prefix {
            font-size: 0.85rem;
            color: var(--primary);
            text-transform: uppercase;
            font-weight: 700;
            letter-spacing: 0.05em;
        }

        .status-badge {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            border-radius: 30px;
            font-size: 0.8rem;
            font-weight: 600;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background-color: var(--text-muted);
        }

        .status-badge.online .status-dot {
            background-color: var(--success);
            box-shadow: 0 0 10px var(--success);
        }

        .status-badge.offline .status-dot {
            background-color: var(--error);
            box-shadow: 0 0 10px var(--error);
        }

        .service-desc {
            font-size: 0.95rem;
            color: var(--text-muted);
            line-height: 1.5;
            margin-bottom: 32px;
            flex-grow: 1;
        }

        .btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            width: 100%;
            padding: 14px 20px;
            border-radius: 14px;
            font-size: 0.95rem;
            font-weight: 600;
            text-decoration: none;
            transition: all 0.3s ease;
            cursor: pointer;
            border: none;
        }

        .btn-primary {
            background: var(--primary);
            color: #ffffff;
            box-shadow: 0 4px 15px var(--primary-glow);
        }

        .btn-primary:hover {
            background: #993ffc;
            box-shadow: 0 6px 20px rgba(138, 43, 226, 0.6);
        }

        .btn-secondary {
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid var(--card-border);
            color: var(--text-main);
        }

        .btn-secondary:hover {
            background: rgba(255, 255, 255, 0.1);
        }

        footer {
            margin-top: auto;
            margin-bottom: 30px;
            font-size: 0.85rem;
            color: var(--text-muted);
        }

        .badge-dns-test {
            margin-top: 20px;
            background: rgba(138, 43, 226, 0.1);
            border: 1px solid rgba(138, 43, 226, 0.2);
            padding: 12px 24px;
            border-radius: 12px;
            display: flex;
            align-items: center;
            gap: 10px;
            font-size: 0.9rem;
            cursor: pointer;
            transition: all 0.3s ease;
        }

        .badge-dns-test:hover {
            background: rgba(138, 43, 226, 0.2);
        }
    </style>
</head>
<body>
    <header>
        <h1>Fultang Developer Gateway Hub</h1>
        <p class="subtitle">Bienvenue sur le portail central des développeurs de la Polyclinique Fultang. Accédez d'ici à toutes les documentations interactives Swagger de vos microservices.</p>
        
        <div style="display: flex; justify-content: center; gap: 15px; flex-wrap: wrap;">
            <a href="/docs" class="badge-dns-test" style="text-decoration: none; color: inherit;">
                🛡️ Consulter la doc globale de la Gateway (/docs)
            </a>
            <div id="dns-trigger" class="badge-dns-test">
                ⚡ Tester la connectivité DNS de l'infrastructure
            </div>
        </div>
    </header>

    <div class="container">
        <div class="grid">
            <!-- Service Personnel -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">auth & users</span>
                            <h2 class="service-title">Service Personnel</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-personnel">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Gère l'authentification centralisée, les utilisateurs (médecins, infirmiers, administratifs), et les profils.</p>
                </div>
                <a href="/personnel/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>

            <!-- Medical Monitoring -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">monitoring</span>
                            <h2 class="service-title">Medical Monitoring</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-medical-backend">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Prend en charge le suivi médical des patients, les constantes vitales, les visites médicales et les dossiers médicaux.</p>
                </div>
                <a href="/medical/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>

            <!-- Gestion Infrastructures -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">infrastructures</span>
                            <h2 class="service-title">Gestion Infrastructures</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-infrastructure-web">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Supervise la logistique, l'état des bâtiments hospitaliers, l'occupation des lits et la gestion des salles de soin.</p>
                </div>
                <a href="/infrastructure/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>

            <!-- Comptabilité Financière -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">finance</span>
                            <h2 class="service-title">Comptabilité Financière</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-compta-financiere-backend">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Assure la gestion financière de l'hôpital, le suivi de la caisse centrale, les dépenses courantes et le plan de compte OHADA.</p>
                </div>
                <a href="/compta-financiere/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>

            <!-- Comptabilité Matière -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">matière & stocks</span>
                            <h2 class="service-title">Comptabilité Matière</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-compta-matiere-backend">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Pilote les flux de matériels médicaux, les stocks durables, les inventaires périodiques et les bons de livraison fournisseurs.</p>
                </div>
                <a href="/compta-matiere/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>

            <!-- Tenant Management -->
            <div class="card">
                <div>
                    <div class="card-header">
                        <div>
                            <span class="service-prefix">multitenant</span>
                            <h2 class="service-title">Tenant Management</h2>
                        </div>
                        <div class="status-badge" id="badge-fultang-tenant-web">
                            <span class="status-dot"></span>
                            <span class="status-text">Vérification...</span>
                        </div>
                    </div>
                    <p class="service-desc">Tient le registre des établissements de santé (tenants) de l'écosystème FullTang — métadonnées uniquement.</p>
                </div>
                <a href="/tenants/docs/" target="_blank" class="btn btn-primary">Consulter Swagger UI ➔</a>
            </div>
        </div>
    </div>

    <footer>
        &copy; 2026 Polyclinique Fultang — Tous droits réservés.
    </footer>

    <script>
        async function checkDNS() {
            try {
                const res = await fetch('/debug-dns');
                const data = await res.json();
                
                Object.keys(data).forEach(host => {
                    const status = data[host];
                    const badge = document.getElementById('badge-' + host);
                    if (badge) {
                        if (status.startsWith('OK')) {
                            badge.className = 'status-badge online';
                            badge.querySelector('.status-text').innerText = 'En ligne';
                        } else {
                            badge.className = 'status-badge offline';
                            badge.querySelector('.status-text').innerText = 'Hors ligne';
                        }
                    }
                });
            } catch (err) {
                console.error("Impossible de joindre l'endpoint DNS", err);
            }
        }

        document.getElementById('dns-trigger').addEventListener('click', () => {
            document.querySelectorAll('.status-text').forEach(t => t.innerText = 'Vérification...');
            checkDNS();
        });

        // Premier chargement automatique
        checkDNS();
    </script>
</body>
</html>"""
    return HTMLResponse(content=html_content)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _tenant_suspended_detail() -> dict:
    """
    Corps structuré d'une suspension de tenant (Cycle de vie du tenant,
    Phase 3) — `error_type` permet au frontend de distinguer ce cas d'un
    403 générique (permission métier insuffisante) sans jamais toucher à
    la gestion existante des 403 "classiques", inchangée par cette phase.
    """
    return {"error_type": "TENANT_SUSPENDED", "message": "Vous avez été suspendu."}


def _tenant_deleted_detail() -> dict:
    """
    Corps structuré d'une suppression DÉFINITIVE de tenant (Cycle de vie
    du tenant, Phase 4) — même mécanisme de détection frontend que
    `_tenant_suspended_detail()` (voir Utils/fultangErrorEvents.js),
    error_type distinct pour un message exact ("n'existe plus", jamais
    "suspendu"). Utilisé partout où une requête proxyfiée référence un
    tenant qui n'existe plus du tout dans le Registre — jamais pour un
    tenant simplement inactif (voir `_tenant_suspended_detail`).
    """
    return {"error_type": "TENANT_DELETED", "message": "Cet établissement n'existe plus."}


def _decode_bearer_token(request: Request) -> Optional[dict]:
    """Décode le JWT porté par le header Authorization, s'il y en a un de valide."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    return decode_token(auth_header.split(" ")[1])


# Headers d'identité injectés exclusivement par la Gateway à partir du JWT
# validé. Un client ne doit JAMAIS pouvoir les fixer lui-même : on les
# retire systématiquement des headers entrants avant de les reconstruire
# depuis le payload décodé (jamais depuis ce que le client a envoyé).
_GATEWAY_INJECTED_HEADERS = {
    "x-user-id", "x-user-roles", "x-user-email", "x-user-nom", "x-user-prenom", "x-tenant-id",
    "x-user-service-id", "x-user-service-nom",
    "x-user-nom-enc", "x-user-prenom-enc", "x-user-service-nom-enc", "x-user-email-enc",
}

# En-têtes dont la valeur peut contenir des accents (« Hélène », « Maternité »).
# httpx n'accepte que l'ASCII dans une valeur texte : un accent faisait
# échouer la requête en erreur 500. Chaque valeur est donc transmise deux fois :
# - « X-...-Enc » : UTF-8 encodé en pourcent, sans perte (à lire en priorité) ;
# - l'en-tête d'origine en octets latin-1, que Django relit tel quel dans
#   request.META, pour les services qui ne lisent pas encore « -Enc »
#   (un caractère hors latin-1, comme « œ », y devient « ? »).
_ENTETES_TEXTE = ("X-User-Nom", "X-User-Prenom", "X-User-Service-Nom", "X-User-Email")


def _encoder_entetes_texte(headers: dict) -> dict:
    for cle in _ENTETES_TEXTE:
        valeur = headers.get(cle)
        if not isinstance(valeur, str):
            continue
        headers[f"{cle}-Enc"] = quote(valeur, safe="")
        headers[cle] = valeur.encode("latin-1", errors="replace")
    return headers


def _strip_client_identity_headers(headers: dict) -> dict:
    """Supprime toute valeur que le client aurait tenté d'injecter pour usurper une identité/un tenant."""
    return {k: v for k, v in headers.items() if k.lower() not in _GATEWAY_INJECTED_HEADERS}


def _build_user_headers(headers: dict, payload: Optional[dict]) -> dict:
    """Injecte X-User-*/X-Tenant-ID à partir d'un JWT déjà décodé et validé par la Gateway.

    `tenant_id` vient exclusivement du JWT signé (voir login()) — jamais
    d'un header ou d'un paramètre fourni par le client.
    """
    if payload:
        headers["X-User-ID"] = str(payload.get("sub", ""))
        headers["X-User-Roles"] = ",".join(payload.get("roles", []) or [])
        if payload.get("tenant_id"):
            headers["X-Tenant-ID"] = str(payload["tenant_id"])
        if payload.get("email"):
            headers["X-User-Email"] = str(payload["email"])
        if payload.get("nom"):
            headers["X-User-Nom"] = str(payload["nom"])
        if payload.get("prenom"):
            headers["X-User-Prenom"] = str(payload["prenom"])
        if payload.get("service_id") not in (None, "", "None"):
            headers["X-User-Service-Id"] = str(payload["service_id"])
        if payload.get("service_nom"):
            headers["X-User-Service-Nom"] = str(payload["service_nom"])
        _encoder_entetes_texte(headers)
    return headers


async def _forward(request: Request, target_url: str, user_payload: Optional[dict] = None) -> Response:
    """Relaie la requête vers target_url et retourne la réponse brute."""
    method = request.method
    content = await request.body()
    headers = dict(request.headers)
    headers.pop("host", None)
    headers = _strip_client_identity_headers(headers)

    # Injection des données utilisateur — le JWT est décodé une seule fois
    # par l'appelant (proxy_catch_all), pour pouvoir aussi vérifier le
    # contexte tenant avant l'appel au microservice.
    headers = _build_user_headers(headers, user_payload)

    try:
        response = await client.request(
            method,
            target_url,
            headers=headers,
            content=content,
            params=request.query_params,
            follow_redirects=True,
        )
        return Response(
            content=response.content,
            status_code=response.status_code,
            headers=dict(response.headers),
        )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"Erreur de communication avec le service : {exc}")
    except (UnicodeError, ValueError, TypeError) as exc:
        # Une valeur d'en-tête impossible à transmettre ne doit plus finir en
        # erreur 500 muette : on la signale clairement.
        logger.error("Relais impossible vers %s : %s", target_url, exc)
        raise HTTPException(status_code=502, detail="La passerelle n'a pas pu transmettre la requête au service.")


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------

@app.post("/auth/login", response_model=TokenResponse, tags=["Authentification"], summary="Connexion utilisateur")
@limiter.limit("5/minute")
async def login(credentials: LoginCredentials, request: Request):
    """
    Authentifie un utilisateur dans le contexte du tenant résolu depuis le
    hostname de la requête, et génère des tokens JWT tenant-aware.

    - **email**: Email de l'utilisateur (Médecin, Admin, etc.)
    - **password**: Mot de passe associé

    Le tenant vient exclusivement de la Tenant Resolution (hostname), jamais
    d'un champ du corps de la requête — un hostname hors convention (ex:
    `localhost`, développement local) résout vers `tenant_id = None`, qui
    correspond au pool de comptes non encore rattachés à un tenant.
    """
    if not credentials.email and not credentials.username:
        raise HTTPException(status_code=400, detail="Email ou nom d'utilisateur requis")

    hostname = request.headers.get("host", "")
    try:
        tenant_context = await tenant_resolver.resolve(hostname)
    except TenantNotFoundError:
        raise HTTPException(status_code=404, detail="Tenant introuvable")
    except TenantInactiveError as exc:
        raise HTTPException(status_code=403, detail=_tenant_suspended_detail())
    except TenantResolutionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    tenant_id = tenant_context.tenant_id if tenant_context else None

    try:
        response = await client.post(
            f"{settings.SERVICE_PERSONNEL_URL}/api/auth/verify/",
            json={**credentials.model_dump(exclude_none=True), "tenant_id": tenant_id}
        )
        if response.status_code == 403:
            # Bon mot de passe, mais compte refusé (en attente d'activation, non
            # actif) : le message du personnel est transmis tel quel (IP-S1-03).
            try:
                detail = response.json().get("detail") or "Ce compte ne peut pas se connecter."
            except ValueError:
                detail = "Ce compte ne peut pas se connecter."
            raise HTTPException(status_code=403, detail=detail)
        if response.status_code != 200:
            raise HTTPException(status_code=401, detail="Identifiants invalides")

        user_data = response.json()

        # tenant_id vient du contexte serveur (Tenant Resolution), jamais de
        # la réponse du Service Personnel ni d'une entrée client.
        token_claims = {
            "sub": str(user_data["id"]),
            "tenant_id": tenant_id,
            "roles": user_data.get("roles") or [],
            "email": user_data.get("email") or "",
            "nom": user_data.get("nom") or "",
            "prenom": user_data.get("prenom") or "",
            "service_id": user_data.get("service_id"),
            "service_nom": user_data.get("service_nom") or "",
        }
        access_token = create_access_token(data=token_claims)
        refresh_token = create_refresh_token(data=token_claims)

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": user_data
        }
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Service Personnel indisponible")


@app.post(
    "/auth/platform-admin/login", response_model=TokenResponse, tags=["Authentification"],
    summary="Connexion Platform Admin",
)
@limiter.limit("5/minute")
async def platform_admin_login(credentials: LoginCredentials, request: Request):
    """
    Authentifie une identité PLATFORM_ADMIN — distincte de `/auth/login`
    (comptes métier d'un tenant).

    Un PLATFORM_ADMIN n'appartient à AUCUN tenant : contrairement à
    `/auth/login`, cet endpoint ne résout JAMAIS de tenant depuis le
    hostname et n'inclut jamais de `tenant_id` dans le JWT émis — le rôle
    et l'identité viennent exclusivement de `tenant-service`
    (`PlatformAdminAuthVerifyView`), jamais du client.
    """
    try:
        response = await client.post(
            f"{settings.SERVICE_TENANT_URL}/api/platform-admin/login/",
            json=credentials.dict(),
        )
        if response.status_code != 200:
            raise HTTPException(status_code=401, detail="Identifiants invalides")

        user_data = response.json()

        token_claims = {
            "sub": str(user_data["id"]),
            "tenant_id": None,
            "roles": user_data.get("roles") or [],
            "email": user_data.get("email") or "",
            "nom": user_data.get("nom") or "",
            "prenom": user_data.get("prenom") or "",
        }
        access_token = create_access_token(data=token_claims)
        refresh_token = create_refresh_token(data=token_claims)

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user": user_data,
        }
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Tenant Service indisponible")


@app.post("/auth/refresh", response_model=TokenRefreshResponse, tags=["Authentification"], summary="Rafraîchir l'access token")
async def refresh_token(body: RefreshRequest):
    """Renouvelle l'access token à partir d'un refresh token valide, en conservant son contexte tenant."""
    refresh_token = body.refresh_token
    payload = decode_token(refresh_token)

    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Refresh token invalide ou expiré")

    user_id = payload.get("sub")
    claims = {
        "sub": user_id,
        "tenant_id": payload.get("tenant_id"),
        "roles": payload.get("roles", []),
        "email": payload.get("email") or "",
        "nom": payload.get("nom") or "",
        "prenom": payload.get("prenom") or "",
        "service_id": payload.get("service_id"),
        "service_nom": payload.get("service_nom") or "",
    }
    claims = await _relire_agent(claims)

    new_access_token = create_access_token(data=claims)
    return {"access_token": new_access_token, "token_type": "bearer"}


async def _relire_agent(claims: dict) -> dict:
    """Relit l'agent au service du personnel avant de prolonger sa session.

    Avant, le nom et le service étaient recopiés de l'ancien jeton pendant 7
    jours : un agent muté gardait la vue de son ancien service. Désormais :
    - agent supprimé ou qui n'est plus « Actif » : session refusée (401) ;
    - nom, prénom et service : valeurs actuelles du personnel ;
    - rôle : conservé (les comptes classés dans la mauvaise table doivent
      d'abord être reclassés, décision en attente) ;
    - personnel injoignable : ancien comportement, signalé dans le journal.
    Les administrateurs de la plateforme (sans établissement) ne sont pas concernés.
    """
    roles = claims.get("roles") or []
    if not claims.get("sub") or not claims.get("tenant_id") or "PLATFORM_ADMIN" in roles:
        return claims
    headers = {
        "X-User-ID": str(claims["sub"]),
        "X-User-Roles": ",".join(roles),
        "X-Tenant-ID": str(claims["tenant_id"]),
        "X-Internal-Service-Token": settings.TENANT_SERVICE_INTERNAL_TOKEN or "",
        "Accept": "application/json",
    }
    try:
        reponse = await client.get(
            f"{settings.SERVICE_PERSONNEL_URL}/api/personnel/{claims['sub']}/", headers=headers, timeout=5.0,
        )
    except httpx.RequestError as exc:
        logger.warning("Prolongation de session sans relecture de l'agent %s : %s", claims["sub"], exc)
        return claims
    if reponse.status_code == 404:
        raise HTTPException(status_code=401, detail="Ce compte n'existe plus : reconnectez-vous.")
    if reponse.status_code != 200:
        logger.warning("Relecture de l'agent %s impossible : HTTP %s", claims["sub"], reponse.status_code)
        return claims
    agent = reponse.json()
    statut = agent.get("statut")
    if statut and statut != "Actif":
        raise HTTPException(status_code=401, detail=f"Ce compte n'est plus actif ({statut}) : contactez le RH.")
    return dict(
        claims,
        nom=agent.get("nom") or "",
        prenom=agent.get("prenom") or "",
        email=agent.get("email") or claims.get("email") or "",
        service_id=agent.get("service"),
        service_nom=agent.get("service_nom") or "",
    )


# ---------------------------------------------------------------------------
# Proxy Schemas (OpenAPI / Swagger UI support)
# Les clients Swagger envoient le referer qui permet d'identifier le service.
# ---------------------------------------------------------------------------

@app.get("/debug-dns")
async def debug_dns():
    import socket
    results = {}
    for host in ["fultang-personnel", "fultang-medical-backend", "fultang-infrastructure-web", "fultang-compta-financiere-backend", "fultang-compta-matiere-backend", "fultang-tenant-web"]:
        try:
            ip = socket.gethostbyname(host)
            results[host] = f"OK ({ip})"
        except Exception as e:
            results[host] = f"ERROR: {str(e)}"
    return results

@app.get("/api/schema/", include_in_schema=False, tags=["Proxy Microservices"])
@app.get("/api/medical-monitoring/schema/", include_in_schema=False, tags=["Proxy Microservices"])
async def smart_schema_proxy(request: Request):
    """
    Renvoie le schéma OpenAPI du microservice approprié selon le header Referer.
    Permet à l'interface Swagger de fonctionner derrière la Gateway.
    """
    referer = request.headers.get("referer", "").lower()
    target_url = None

    if "personnel" in referer:
        target_url = f"{settings.SERVICE_PERSONNEL_URL}/api/schema/"
    elif "medical" in referer:
        target_url = f"{settings.SERVICE_MEDICAL_URL}/api/medical-monitoring/schema/"
    elif "infrastructure" in referer:
        target_url = f"{settings.SERVICE_INFRASTRUCTURE_URL}/api/schema/"
    elif "compta-financiere" in referer:
        target_url = f"{settings.SERVICE_COMPTA_FINANCIERE_URL}/api/schema/"
    elif "compta-matiere" in referer:
        target_url = f"{settings.SERVICE_COMPTA_MATIERE_URL}/api/schema/"
    elif "tenants" in referer:
        target_url = f"{settings.SERVICE_TENANT_URL}/api/schema/"

    if target_url:
        async with httpx.AsyncClient() as c:
            resp = await c.get(target_url)
            return Response(
                content=resp.content,
                status_code=resp.status_code,
                headers=dict(resp.headers),
            )

    raise HTTPException(status_code=404, detail="Schéma OpenAPI non trouvé. Vérifiez le header Referer.")


# ---------------------------------------------------------------------------
# Catch-all Proxy
# Routage :
#   /personnel/**  → SERVICE_PERSONNEL_URL  → /api/**
#   /medical/**    → SERVICE_MEDICAL_URL    → /api/medical-monitoring/**
#   /infrastructure/** → SERVICE_INFRASTRUCTURE_URL → /api/**
# ---------------------------------------------------------------------------

@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"], tags=["Proxy Microservices"], summary="Routage vers les microservices")
async def proxy_catch_all(path: str, request: Request):
    """
    Route toutes les requêtes vers les microservices correspondants.

    ### Routage actuel :
    - `/personnel/**` → **Service Personnel** (`/api/**`)
    - `/medical/**` → **Medical Monitoring** (`/api/medical-monitoring/**`)
    - `/infrastructure/**` → **Gestion Infrastructures** (`/api/**`)
    - `/tenants/**` → **Tenant Management** (`/api/**`)

    ### Exemples :
    - `GET /personnel/medecins/` → `GET http://fultang-personnel:8000/api/medecins/`
    - `GET /medical/patients/` → `GET http://fultang_medical_backend:8000/api/medical-monitoring/patients/`
    - `GET /infrastructure/batiments/` → `GET http://fultang_infrastructure_web:8000/api/batiments/`

    ### Headers injectés par la Gateway (jamais acceptés depuis le client) :
    - `X-User-ID`: ID de l'utilisateur (si authentifié)
    - `X-User-Roles`: Rôles de l'utilisateur (si authentifié)
    - `X-Tenant-ID`: Tenant associé à l'utilisateur, extrait du JWT signé (si présent)

    ### Tenant Resolution (Phase 2.1) :
    Le hostname de la requête (`<tenant_identifier>.fulltang.com`) est
    résolu auprès du Tenant Service avant le routage. Un hostname hors
    convention (ex: `localhost`, utilisé en développement) n'est PAS une
    erreur : la requête continue simplement sans contexte tenant, comme
    avant cette phase.

    ### Tenant-Aware Authentication :
    Si la requête est authentifiée (Bearer JWT) ET porte sur un tenant
    résolu, le tenant du token doit correspondre au tenant demandé — sinon
    403. Le tenant demandé vient uniquement de la Tenant Resolution
    (hostname) ; le tenant de l'utilisateur vient uniquement du JWT signé
    à la connexion. Un token invalide/expiré ou une requête anonyme ne
    déclenchent PAS cette vérification : le comportement d'authentification
    existant (401 en aval) reste inchangé dans ces cas.
    """
    # --- Tenant Resolution : hostname → TenantContext -------------------
    hostname = request.headers.get("host", "")
    try:
        tenant_context = await tenant_resolver.resolve(hostname)
    except TenantNotFoundError:
        # Un sous-domaine tenant inconnu / faux doit rester un 404 générique
        # du frontend d'accès public (landing/login). Le cas "tenant supprimé
        # définitivement" est réservé aux sessions déjà ouvertes et au JWT
        # d'un ancien tenant encore présent dans le registre de manière
        # transitoire, signalé par la logique plus bas (live_status is None).
        raise HTTPException(status_code=404, detail="Tenant introuvable")
    except TenantInactiveError as exc:
        raise HTTPException(status_code=403, detail=_tenant_suspended_detail())
    except TenantResolutionError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    request.state.tenant_context = tenant_context

    # --- Tenant-Aware Authentication : tenant demandé vs tenant du token --
    # Décodé une seule fois ici, réutilisé par _forward() pour les headers
    # X-User-*. Un payload absent (pas de token, ou invalide/expiré) ne
    # bloque rien ici — c'est le rôle de l'authentification en aval.
    user_payload = _decode_bearer_token(request)
    tenant_context = tenant_resolver.contexte_pour_le_jeton(hostname, tenant_context, user_payload)
    request.state.tenant_context = tenant_context
    if tenant_context is not None and user_payload is not None:
        if user_payload.get("tenant_id") != tenant_context.tenant_id:
            raise HTTPException(
                status_code=403,
                detail="Ce token n'est pas valide pour l'établissement demandé.",
            )

    # --- Suspension d'un tenant — vérifiée même hors convention hostname
    # (Cycle de vie du tenant, Phase 3) -----------------------------------
    # `tenant_context` n'est renseigné QUE si le hostname suit la
    # convention `<identifier>.<root_domain>` — en développement local
    # (hostname `localhost`), `tenant_context` est `None` et le contrôle
    # de statut ci-dessus (fait par `resolve()`) n'a jamais lieu. Un JWT
    # émis AVANT la suspension du tenant qu'il porte resterait alors
    # valide indéfiniment, puisqu'un JWT est stateless : rien ne le
    # révoque automatiquement. On revérifie donc ici le statut ACTUEL du
    # tenant nommé dans le token lui-même, chaque fois que la résolution
    # hostname n'a rien tranché — jamais un second appel quand
    # `tenant_context` existe déjà (son statut ACTIVE est garanti par
    # construction, voir TenantContext.__doc__).
    if tenant_context is None and user_payload is not None and user_payload.get("tenant_id"):
        try:
            live_status = await tenant_resolver.get_tenant_status(user_payload["tenant_id"])
        except TenantResolutionError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        if live_status is None:
            # Tenant absent du Registre — supprimé définitivement (§14.14),
            # jamais simplement inactif : message distinct de la suspension
            # (voir _tenant_deleted_detail), même mécanisme de détection
            # frontend.
            raise HTTPException(status_code=404, detail=_tenant_deleted_detail())
        if live_status != "ACTIVE":
            raise HTTPException(status_code=403, detail=_tenant_suspended_detail())

    target_url = None

    # --- Service Personnel : /personnel/<sub_path> → /api/<sub_path>
    if path.startswith("personnel"):
        sub_path = path[len("personnel"):].lstrip("/")
        # Si sub_path est vide, on renvoie vers la racine /api/
        internal_path = sub_path if sub_path.startswith("api") else f"api/{sub_path}"
        target_url = f"{settings.SERVICE_PERSONNEL_URL}/{internal_path}"

    # --- Medical Monitoring : /medical/<sub_path> → /api/medical-monitoring/<sub_path>
    elif path.startswith("medical"):
        sub_path = path[len("medical"):].lstrip("/")
        internal_path = f"api/medical-monitoring/{sub_path}".rstrip("/") + "/"
        internal_path = internal_path.replace("//", "/")
        target_url = f"{settings.SERVICE_MEDICAL_URL}/{internal_path}"

    # --- Gestion Infrastructures : /infrastructure/<sub_path> → /api/<sub_path>
    elif path.startswith("infrastructure"):
        sub_path = path[len("infrastructure"):].lstrip("/")
        internal_path = sub_path if sub_path.startswith("api") else f"api/{sub_path}"
        target_url = f"{settings.SERVICE_INFRASTRUCTURE_URL}/{internal_path}"

    # --- Comptabilité Financière : /compta-financiere/<sub_path> → /api/<sub_path>
    elif path.startswith("compta-financiere"):
        sub_path = path[len("compta-financiere"):].lstrip("/")
        internal_path = sub_path if sub_path.startswith("api") else f"api/{sub_path}"
        target_url = f"{settings.SERVICE_COMPTA_FINANCIERE_URL}/{internal_path}"

    # --- Comptabilité Matière : /compta-matiere/<sub_path> → /api/compta_matiere/<sub_path>
    elif path.startswith("compta-matiere"):
        sub_path = path[len("compta-matiere"):].lstrip("/")
        if sub_path.startswith("api/compta_matiere"):
            internal_path = sub_path
        elif sub_path.startswith("api"):
            internal_path = f"api/compta_matiere/{sub_path[len('api'):].lstrip('/')}"
        else:
            internal_path = f"api/compta_matiere/{sub_path}"
        target_url = f"{settings.SERVICE_COMPTA_MATIERE_URL}/{internal_path}"

    # --- Tenant Management : /tenants/<sub_path> → /api/<sub_path>
    elif path.startswith("tenants"):
        sub_path = path[len("tenants"):].lstrip("/")
        internal_path = sub_path if sub_path.startswith("api") else f"api/{sub_path}"
        target_url = f"{settings.SERVICE_TENANT_URL}/{internal_path}"

    if not target_url:
        raise HTTPException(
            status_code=404,
            detail=f"Route '/{path}' introuvable. Préfixes valides : /personnel/, /medical/, /infrastructure/, /compta-financiere/, /compta-matiere/, /tenants/"
        )

    return await _forward(request, target_url, user_payload)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@app.on_event("shutdown")
async def shutdown_event():
    await client.aclose()
