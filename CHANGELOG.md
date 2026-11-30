# Changelog

## [Unreleased]

### Fixed
- Izolarea cache-ului dupa cererea completa fara ID si transport, pentru a evita
  reutilizarea cookie-urilor DNS si a raspunsurilor pentru setari EDNS incompatibile.
- Instructiuni de pornire aliniate cu porturile Docker reale si cu upstream-ul local.

### Added
- Server DNS UDP cu forwarding către resolver real.
- Blocklist (domenii + subdomenii) → NXDOMAIN.
- Cache cu respectarea TTL (LRU).
- DNS peste TCP.
- Rate limiting per client.
- Statistici și pagină web cu domeniile blocate.
- Docker Compose, CI (ruff + pytest + docker build).
- Panou responsive cu tema intunecata, actualizare la 2 secunde fara refresh,
  grafic de trafic pe sesiune si avertizare/reconectare la erori.
- Lista extinsa StevenBlack cu surse si licenta pastrate; comparatie cu / fara
  filtrare prin variabila `BLOCKLIST`.
- Upstream Docker configurabil prin `UPSTREAM` si excluderi pentru contextul de build.
- Teste de regresie pentru cookie-uri DNS, flag-uri si setari EDNS;
  teste HTTP pentru panou, resurse statice si restrictia rutelor.
- Instructiuni pentru demo, revenirea la DNS-ul initial si raport de verificare.
- Test automat al imaginii Docker cu cereri DNS UDP/TCP si verificarea panoului HTTP,
  inclus in CI, fara dependenta de DNS extern.
- Badge CI in README si excluderea fisierelor `.env` din Git.

Versiunea `v1.0` si data publicarii vor fi adaugate dupa finalizarea verificarilor,
review-urilor si lansarii reale in repository.
