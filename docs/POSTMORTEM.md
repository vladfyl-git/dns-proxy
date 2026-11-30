# Verificare si postmortem

Data verificarii locale: 2026-11-30.

Acest raport descrie lucrul verificat local. Nu reprezinta un raport de bug bounty
intre echipe si nu certifica finalizarea procesului GitHub Classroom.

## Rezultate locale

- Implementate: UDP, forwarding, blocklist cu subdomenii si NXDOMAIN, cache LRU
  cu TTL descrescator, TCP, rate limiting si statistici web.
- Ruff si toate cele 28 de teste pytest au trecut la verificarea locala, inclusiv
  smoke test-ul containerului. Fara `DNSPROXY_TEST_IMAGE`, ruleaza 27 de teste,
  iar testul Docker este omis explicit. Testele de integrare folosesc un upstream
  fals local, fara dependenta de internet.
- Docker a fost construit si pornit cu utilizator non-root, filesystem read-only,
  capabilitati eliminate si `no-new-privileges`.
- Interogarile reale prin proxy au demonstrat rezolvare pentru domenii permise
  prin UDP si TCP, NXDOMAIN pentru domenii blocate si subdomenii, precum si
  cresterea contorului de cache.
- Panoul a fost verificat in browser pentru actualizari live, grafic, layout mobil,
  afisarea domeniilor ca text, eroare de conexiune si revenire automata.
- Repository-ul este disponibil la https://github.com/vladfyl-git/dns-proxy.
  CI a rulat cu succes pe GitHub; aceasta nu confirma inscrierea prin Classroom
  sau efectuarea review-urilor intre colegi.

## Probleme intalnite si rezolvare

### Porturi ocupate

Portul 5353/UDP era ocupat de servicii/aplicatii care folosesc mDNS.
Rularea Python a fost mutata pe 15353; Docker publica in configuratia curenta
DNS pe `127.0.0.1:53` si panoul pe `127.0.0.1:18080`.

### Upstream inaccesibil prin UDP

Interogarile UDP directe catre 1.1.1.1 si 8.8.8.8 expirau in reteaua de test.
Resolverul routerului, 192.168.1.1, a raspuns. Configuratia permite acum alegerea
upstream-ului prin variabila `UPSTREAM`. Nu a fost stabilita cauza exacta a
restrictionarii UDP catre resolverele publice.

### Cookie DNS reutilizat din cache

Cheia initiala a cache-ului distingea doar numele, tipul, clasa si prezenta EDNS.
Astfel, un raspuns cu cookie-ul unui client putea fi trimis altui client,
iar `dig` afisa `Client COOKIE mismatch`. Aceeasi cheie ignora si alte diferente
relevante: flag-uri, dimensiune UDP si optiuni EDNS.

Testele noi au reprodus problema inaintea corectiei. Cheia include acum toti
octetii cererii in afara ID-ului de tranzactie si transportul folosit.
Testele verifica separarea cookie-urilor si a setarilor EDNS, precum si pastrarea
hit-urilor pentru cereri compatibile cu ID-uri diferite.
La verificarea reala nu a mai aparut `Client COOKIE mismatch`. Routerul a omis
uneori complet OPT/COOKIE; de aceea testele de regresie cu raspunsuri controlate
sunt dovada determinista a izolarii cookie-urilor, nu simpla absenta avertismentului.

### Diferenta dintre teste automate si utilizarea reala

Testele initiale nu surprindeau problema cookie-urilor sau limitarile retelei.
Verificarea cu `dig`, Docker si browserul completeaza testele cu upstream fals;
trecerea testelor nu garanteaza ca orice mediu sau caz de protocol este acoperit.

## Limitari

Vezi [DESIGN.md](DESIGN.md#limitări-cunoscute-de-menționat-în-postmortem).
Lista externa poate bloca domenii utile si nu elimina reclame servite de pe
acelasi domeniu ca pagina. Nu este implementat DNSSEC local, DoH/DoT sau un
istoric persistent al statisticilor. Cache-ul negativ nu acopera integral RFC 2308.
Rate limiting-ul per IP poate limita mai multi clienti aflati in spatele NAT.

## Ce trebuie completat de echipa inaintea predarii

- [ ] Creat/utilizat repository-ul GitHub Classroom.
- [x] Repository GitHub creat si cod incarcat.
- [ ] Contributii reale, commit-uri regulate, PR-uri si review-uri conform fisei.
- [x] CI verde pe GitHub: Ruff, pytest si build Docker.
- [ ] Demo-urile intermediare cerute si pregatirea prezentarii finale de 10 minute.
- [ ] Fiecare membru poate explica protocolul si codul prezentat.
- [ ] Testare bug bounty autorizata intre echipe, cu rapoarte si rezultate reale.
- [ ] Actualizarea acestui raport cu constatarile bug bounty, corectiile si retestarile.
- [ ] Verificarea descrierii utilizarii AI astfel incat sa reflecte contributiile reale.
- [ ] Review final, data de release in CHANGELOG si tag-ul `v1.0` in Git.

Nu se completeaza retroactiv rezultate, review-uri sau contributii care nu au avut loc.
