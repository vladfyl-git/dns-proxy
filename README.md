# Proxy DNS cu blocklist

[![CI](https://github.com/vladfyl-git/dns-proxy/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vladfyl-git/dns-proxy/actions/workflows/ci.yml)

Un filtru DNS asemănător cu Pi-hole, scris de la zero în Python (fără dependențe externe).
Primește interogări DNS pe UDP și TCP, le trimite unui resolver real și întoarce răspunsul;
domeniile din blocklist primesc `NXDOMAIN`.

## Funcționalități
**MVP:** server UDP · forwarding către resolver real · blocklist (cu subdomenii) → NXDOMAIN.

**Extensii:** cache care respectă TTL-ul (LRU, TTL scăzut în timp) · statistici + pagină web
cu domeniile blocate · DNS peste TCP · rate limiting per client (token bucket).

## Cum rulezi

### Docker (configuratia locala)

Ai nevoie de Docker cu pluginul Compose si de `dig` pentru verificarile manuale.
Din directorul proiectului:

```bash
docker compose up --build -d
docker compose ps
dig @127.0.0.1 example.com                 # NOERROR si adrese IP
dig @127.0.0.1 ads.doubleclick.net         # NXDOMAIN
dig +tcp @127.0.0.1 example.com            # DNS peste TCP
```

Pagina de statistici: http://127.0.0.1:18080 (JSON: `/api/stats`).
DNS este publicat doar pe `127.0.0.1:53` (UDP si TCP); in container ruleaza pe 5353.
Containerul ruleaza non-root, cu filesystem read-only, fara capabilitati Linux
si cu `no-new-privileges`.

Upstream-ul implicit este `192.168.1.1:53`, verificat in reteaua locala de dezvoltare.
Pe alta retea alege un resolver accesibil, de exemplu din configuratia DNS a sistemului:

```bash
env UPSTREAM=192.168.1.1:53 docker compose up -d
```

Inlocuieste adresa cu resolverul tau; nu folosi `127.0.0.1` sau adresa propriului
proxy ca upstream. Configuratia personalizata trebuie pastrata la comenzile Compose
ulterioare, fie prin acelasi `env`, fie intr-un fisier local `.env`, neversionat.
In reteaua de dezvoltare, `1.1.1.1:53` si `8.8.8.8:53` nu raspundeau prin UDP;
un timeout nu inseamna automat o eroare a proxy-ului.

Daca portul 53 este ocupat, modifica doar porturile gazdei in `docker-compose.yml`
in `127.0.0.1:15353:5353/udp` si `127.0.0.1:15353:5353/tcp`, apoi foloseste
`dig @127.0.0.1 -p 15353 example.com`. Setarile DNS obisnuite ale sistemului nu
permit alegerea acestui port alternativ.

### Panou live

Panoul afiseaza contoare, procentul de blocare, uptime si topuri de domenii,
actualizate automat la 2 secunde, fara reincarcarea paginii. Graficul de trafic
arata ultimele 60 de esantioane colectate cat timp pagina este deschisa, nu un
istoric persistent. La pierderea conexiunii, datele vechi raman vizibile cu un
avertisment si panoul reincerca automat. Interfata nu necesita servicii externe;
fara JavaScript, statisticile initiale raman disponibile prin reincarcare manuala.

### Fara Docker

Python 3.12 sau mai nou; aplicatia nu necesita pachete externe:

```bash
python3 -m dnsproxy --port 15353 --web-port 18080 --upstream 192.168.1.1:53 --blocklist blocklists/stevenblack.hosts --verbose
```

Testeaza cu `dig @127.0.0.1 -p 15353 example.com`. Portul 15353 evita portul 53
al resolverului de sistem si portul 5353 folosit frecvent de mDNS.
Nu porni simultan aceasta varianta si Docker pe acelasi port web.
Opresti procesul cu `Ctrl+C`.

Lista tuturor optiunilor si valorilor implicite:

```bash
python3 -m dnsproxy --help
```

Implicit, varianta Python foloseste lista mica `blocklists/blocklist.txt`.
Optiunile includ `--rate` (cereri/s per IP, 0 dezactiveaza limita), `--burst`,
`--listen-host`, `--web-host`, `--web-port` si `--blocklist`.

## Test in browser cu lista extinsa

Configuratia Docker locala publica DNS pe `127.0.0.1:53`, pagina web pe
http://127.0.0.1:18080 si foloseste upstream-ul `192.168.1.1:53`.
Adresa upstream trebuie adaptata retelei; nu trebuie sa indice inapoi la proxy.
Browserul trebuie sa foloseasca DNS-ul sistemului, configurat catre proxy,
nu un furnizor separat DNS-over-HTTPS.

### Trimiterea traficului browserului prin proxy

Acest pas este optional si modifica temporar DNS-ul sistemului Linux.
Verifica intai ca interogarile explicite `dig @127.0.0.1` de mai sus functioneaza.
Pe sisteme cu `systemd-resolved` si autorizare Polkit disponibila:

```bash
ip route show default
```

Identifica interfata activa dupa `dev`. Exemplul de mai jos foloseste `enp13s0`;
inlocuieste numele cu interfata ta:

```bash
pkexec /usr/bin/resolvectl dns enp13s0 127.0.0.1
pkexec /usr/bin/resolvectl domain enp13s0 '~.'
pkexec /usr/bin/resolvectl flush-caches
dig example.com
dig ads.doubleclick.net
```

Linia `SERVER` trebuie sa indice proxy-ul (sau stub-ul local care il foloseste).
VPN-urile si alte interfete pot schimba ruta DNS; verifica rezultatul efectiv.
In browser dezactiveaza temporar Secure DNS/DoH, apoi inchide complet si redeschide
browserul. Nu dezactiva Safe Browsing sau verificarile HTTPS.

### Lista si comparatia cu / fara filtrare

Docker foloseste implicit `blocklists/stevenblack.hosts`, descarcat din
[StevenBlack/hosts](https://github.com/StevenBlack/hosts) (varianta de baza:
adware + malware). Fisierul pastreaza sursele originale in comentarii;
licenta proiectului sursa este in `blocklists/stevenblack.LICENSE`.
Lista initiala, mica, ramane in `blocklists/blocklist.txt`.
Lista extinsa nu se actualizeaza automat; dupa modificarea ei reconstruieste
imaginea cu `docker compose up --build -d`.

Pornire cu filtrare:
```bash
docker compose up --build -d
```

Comparatie fara filtrare, pastrand serverul DNS functional:
```bash
env BLOCKLIST= docker compose up -d
```

Reactivare filtrare:
```bash
docker compose up -d
```

Dupa fiecare schimbare, goleste cache-ul DNS al sistemului si inchide complet
browserul, apoi redeschide acelasi site. Dezactiveaza blocarea reclamelor din
browser/extensii doar pe site-ul testat, pentru a izola efectul proxy-ului.
Urmareste cererile blocate in pagina web si in panoul Network al browserului.
Nu opri serverul cat timp DNS-ul sistemului indica spre el: dezactiveaza doar
filtrarea cu comanda de mai sus. Repornirea reseteaza statisticile.
Reclamele servite de acelasi domeniu ca site-ul nu pot fi eliminate selectiv
prin DNS; disparitia tuturor reclamelor nu este garantata.

### Revenire si oprire

Restabileste DNS-ul sistemului INAINTE sa opresti serverul, cu interfata folosita
la configurare:

```bash
pkexec /usr/bin/resolvectl revert enp13s0
pkexec /usr/bin/resolvectl flush-caches
docker compose down
```

Reactiveaza Secure DNS si protectiile browserului daca le-ai dezactivat pentru demo.
Comenzile `resolvectl` nu sunt necesare daca ai folosit doar `dig @127.0.0.1`.

## Teste

Foloseste un mediu virtual pentru a nu modifica Python-ul sistemului:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/pytest -q
```
Testele acoperă parsarea DNS (inclusiv pachete malformate), blocklist, cache (cu ceas fals),
rate limiter, izolarea cookie-urilor si optiunilor EDNS in cache, logica proxy,
pagina web/API/resursele statice si un test cap-coada UDP+TCP cu upstream fals local.
CI ruleaza Ruff, pytest, validarea configuratiei Compose si `docker build` pe
fiecare PR si la push pe `main`. Dupa build, porneste imaginea si testeaza efectiv
blocarea DNS prin UDP/TCP, contoarele HTTP si prezenta resurselor panoului.
Testul containerului foloseste porturi aleatoare legate doar de loopback,
nu modifica DNS-ul sistemului si elimina containerul propriu la final.
Nu are nevoie de un resolver extern: verifica domenii blocate; forwarding-ul
este verificat separat de testul de integrare cu upstream fals.

Pentru a rula si testul Docker local:

```bash
docker build -t dnsproxy:ci .
env DNSPROXY_TEST_IMAGE=dnsproxy:ci .venv/bin/pytest -q
```

Fara `DNSPROXY_TEST_IMAGE`, testul containerului este omis explicit, iar restul
suitei poate rula fara Docker.

## Scenariu de demo (10 minute)

1. Arata fluxul din design: client -> blocklist -> cache -> upstream.
2. Porneste cu Compose si arata starea containerului.
3. Demonstreaza `NOERROR`, `NXDOMAIN`, blocarea unui subdomeniu si DNS peste TCP.
4. Repeta aceeasi interogare cu `+nocookie` si urmareste contorul `cached` si TTL-ul.
5. Deschide panoul live; genereaza cereri si explica graficul, contoarele si limitele.
6. Optional, compara acelasi site cu / fara filtrare, fara adblock in browser.
7. Prezinta testele, CI, rezultatele reale de bug bounty si limitarile cunoscute.

Pentru rate limiting, testul automat `test_rate_limit_admit` foloseste o limita mica
si verifica exact cererile acceptate/refuzate, fara flood asupra retelei.
Rate limiter-ul identifica IP-ul vazut de server, nu utilizatorul sau fila;
in spatele NAT/Docker, mai multi clienti pot imparti aceeasi limita.

## Structură
`dnsproxy/dns.py` parsare pachete · `blocklist.py` · `cache.py` · `ratelimit.py` ·
`stats.py` · `server.py` (proxy + UDP + TCP) · `webui.py` · `__main__.py` (CLI).
Arhitectura și protocolul: [docs/DESIGN.md](docs/DESIGN.md).
Modificări: [CHANGELOG.md](CHANGELOG.md).
Starea verificarii si pasii ramasi pentru predare: [docs/POSTMORTEM.md](docs/POSTMORTEM.md).

## Cum am folosit AI

AI-ul ne-a ajutat să înțelegem fluxul cererilor DNS, funcționarea
cache-ului cu TTL și diferența dintre transportul UDP și TCP.
L-am folosit și pentru îndrumare la testare, configurarea Docker
și integrarea unei liste mai mari de domenii blocate.

Unele recomandări au necesitat adaptare: portul 5353 era deja
ocupat, serverul 1.1.1.1 nu răspundea prin UDP în rețeaua locală,
iar comenzile de autentificare sugerate inițial nu funcționau
în mediul nostru. Am verificat recomandările prin teste automate
și prin interogări DNS și navigare în browser.
