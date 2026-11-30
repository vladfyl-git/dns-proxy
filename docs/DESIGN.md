# Design

## Arhitectură
```
client --UDP/TCP--> [admit: rate limit] -> [parse] -> [blocklist?] --da--> NXDOMAIN
                                                |nu
                                          [cache?] --hit--> raspuns din cache (ID nou, TTL scazut)
                                                |miss
                                      [forward upstream UDP, fallback TCP la TC] -> cache.put -> client
                                                |eroare/timeout
                                             SERVFAIL
```
Componente: `DNSProxy.handle_query` (logica, independentă de rețea, testabilă cu un forwarder fals),
`serve_udp` (un socket + pool de thread-uri), `ThreadingTCP` (un thread/conexiune),
`Stats` (contoare thread-safe), `webui` (HTTP read-only).
Cererile simultane sunt limitate de un semafor comun (`workers`, implicit 32).

## Protocol (RFC 1035)
Mesaj = Header(12 B: ID, FLAGS, QD/AN/NS/AR count) + Question + Answer + Authority + Additional.
Nume = etichete prefixate cu lungime, terminate cu `0x00`; pot fi comprimate cu pointeri (`11xxxxxx`).
- **UDP:** un datagram = un mesaj. **TCP:** fiecare mesaj e precedat de 2 octeți cu lungimea.
- **NXDOMAIN:** header cu QR=1, RA=1, RD copiat, RCODE=3, 1 întrebare, 0 răspunsuri.
- **Cache:** cheia = (cererea bruta fara ID-ul de tranzactie, transport UDP/TCP).
  Astfel se pastreaza distincte cookie-urile DNS, flag-urile RD/CD/DO, dimensiunea
  UDP anuntata si toate optiunile EDNS. Cereri identice in rest pot reutiliza
  raspunsul cu ID nou; diferentele de capitalizare a numelui au intrari separate.
  Alegerea conservatoare evita reutilizarea intre cereri incompatibile, cu pretul
  unui numar mai mic de hit-uri pentru clienti cu optiuni diferite.
  Valoarea = răspunsul brut + offseturile TTL-urilor.
  Expiră la `min(TTL)` (maxim 3600 s). La hit: ID-ul din cerere, TTL-uri = TTL − timp scurs.
  Se cache-uiesc doar NOERROR/NXDOMAIN, nu și răspunsurile trunchiate sau cu TTL 0.
- **Upstream:** UDP cu timeout; dacă bitul TC e setat, se reia pe TCP. Cererile TCP merg pe TCP.
- **Web:** HTML initial randat de server, CSS si JavaScript locale. Browserul cere
  `/api/stats` la 2 secunde, fara cereri suprapuse, cu timeout de 5 secunde.
  Graficul retine cel mult 60 de diferente intre contoare in pagina curenta;
  nu este un jurnal de interogari sau un istoric persistent. Eroarea de conexiune
  este afisata explicit; datele anterioare sunt pastrate pana la reconectare.

## Model de amenințare și apărări (pentru bug bounty)
| Atac | Apărare |
|---|---|
| Pachete malformate / trunchiate | Parser strict cu verificări de lungime; test pentru fiecare prefix trunchiat |
| Bucle de compresie (pointer către sine) | Maxim 16 salturi |
| Flood de cereri de la un client | Token bucket per IP, verificat înaintea oricărei alte munci |
| Epuizare resurse (thread-uri, memorie) | Semafor pe cereri simultane; cache LRU, rate-limiter și statistici cu număr maxim de intrări |
| Reflexie/amplificare (IP sursă fals) | Pe UDP cererile peste limită sunt ignorate, nu primesc răspuns; răspunsurile primite sunt ignorate |
| Răspunsuri false de la „upstream" | Socket nou per cerere (port sursă aleator), se acceptă doar IP+port upstream și același ID, cu deadline total |
| XSS prin nume de domenii pe pagina web | `html.escape` la randare, `textContent` in browser; CSP cu `default-src 'none'` si resurse/conexiuni doar same-origin, fara scripturi inline |
| Cookie DNS sau optiuni EDNS reutilizate intre clienti | Cheia cache-ului include cererea completa fara ID si transportul; teste cu cookie-uri si setari EDNS diferite |
| Injecție în loguri | Numele se loghează cu `%r` |
| Clienți TCP lenți (Slowloris) | Timeout 5 s pe operație, max 20 cereri/conexiune, limită de conexiuni simultane |
| Compromiterea containerului | Utilizator non-root, `read_only`, `cap_drop: ALL`, `no-new-privileges`; web UI doar pe 127.0.0.1 |

## Limitări cunoscute (de menționat în postmortem)
- Fără DNSSEC și fără randomizarea ID-ului către upstream (se păstrează ID-ul clientului).
- Fără DoT/DoH; doar upstream IPv4.
- Un client TCP lent poate ocupa un slot până la 5 s per operație.
- La spoofing UDP cu multe IP-uri sursă, rate limiter-ul își poate evacua intrările vechi.
- Statisticile sunt doar în memorie (se pierd la repornire).
- Nu exista validare DNSSEC locala, filtrare HTTP sau eliminare cosmetica a reclamelor.
- Raspunsurile negative nu implementeaza integral semantica de cache din RFC 2308;
  blocarile NXDOMAIN generate local nu au SOA si nu sunt stocate de cache-ul proxy-ului.
- Lista extinsa este un snapshot extern, nu un serviciu de actualizare automata;
  pot exista false pozitive.
- DNS-over-HTTPS din browser poate ocoli proxy-ul; DNS-ul sistemului trebuie
  restabilit inainte de oprirea proxy-ului folosit ca resolver local.
- Limita per IP poate afecta trafic legitim intens si clienti care impart acelasi
  IP prin NAT sau Docker. Valorile implicite sunt 20 cereri/s, burst 40.
- Tabelul descrie masuri implementate, nu certifica absenta vulnerabilitatilor.
  Rapoartele de bug bounty si rezultatele testarilor intre echipe se documenteaza separat.
