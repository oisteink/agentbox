# Proxyoppgradering og nødstopp (#12)

Status: krav samlet; research og plan gjenstår. Ingen implementasjon valgt.

Mål: en pålitelig nødbrems virker selv mens vanlig kontrollarbeid er opptatt.
Proxykomponenten oppgraderes av installeren, og nøkler gis via plassholderbytte.

Krav:
- Proxy stop tvinger proxyen ned uten å vente bak imagebygg/operasjonslåsen.
  Bekreft faktisk fjerning før nettet rapporteres stengt; ingen falsk suksess.
- `stop NAVN --force` bryter trafikk og stopper agent/proxy uten normal
  avslutningsventing eller aktive sesjoner. Keep-running overstyres. Stans
  skjer før tyngre opprydding; vedvarende lag bevares som ved vanlig stop.
  Ikke-persistente ressurser fjernes, med eventuelt eksplisitt cleanup-pending.
- Pending startup, gamle finally-er og automatiske mekanismer skal ikke
  gjenopprette ressurser etter brems. Ny oppstart krever eksplisitt handling.
  Full ressursidentitet og andre miljøer beskyttes. Mount-/volumdata beholdes.
- Global inngang skal være lett å finne, uten ny agentbox.service. Kandidat:
  `abx stop --all --force`, med klart avgrenset Agentbox-eierskap. Ikke berør
  andre Docker-instanser. Samme primitive skal brukes globalt og per miljø.
- Observerbar tidsgrense skal fastsettes og verifiseres. Docker-/kernel-/
  transportfeil gir konkret feil eller delresultat, ikke udokumentert absolutt
  umiddelbarhet. Undersøk treg og utilgjengelig daemon.
- Installer bygger proxy når lokal installert kilde er endret, gjenbruker ved
  uendret kilde og beholder tidligere gyldig tag ved byggfeil. Håndter stoppede
  gamle proxycontainere; neste relevante miljøstart bruker riktig image.
- Fjern brukerkommando proxy build og login-api-key med kontrollkode,
  completion og dokumentasjon. Ingen aliaser eller migrasjonslag.
- Proxy apply beholder agentlaget ved oppdatering av nettverk/tokens. Rotate-ca
  stopper miljøet og bytter CA/public bundle; neste start bruker ny CA.
  Privat CA deles aldri med agenten. Eksisterende token-/destinasjonsvern beholdes.
- API-nøkler går via plassholderbytte. Nettleser/device-login gjøres i klienten.
  Bedrock-kompatibilitet påstås ikke uten prøver av pinnede klienter/CA/
  region/endepunkt/streaming. SigV4 er ikke enkel headerutskifting. Ingen ekte
  modellkall eller tokens uten eksplisitt operatørtilgang.
- Produktdok, isoleringsbegrensninger, arkitektur/C4 og teststatus oppdateres
  på samme gren før merge. Behold fast socket, identitetskontroll og avgrenset
  sudo-hjelper. Ikke nye containerprivilegier eller root-kanaler.

Målbare prøver: brems under faktisk langt imagebygg, aktiv/pending oppstart og
parallelle kommandoer; faktisk trafikkstans, ingen gjenoppstandelse, annet miljø
fortsetter; global brems; feil/timeout når daemon er utilgjengelig; persistent
lag og mounts bevares, false-ressurser ryddes. Installer ved uendret/endret/
ugyldig proxykilde med gamle containere, bruk av riktig proxy-ID ved neste
start, apply/CA og full eksisterende proxy-/isoleringspakke. Gjør små tekniske
prober i research, deretter samlet implementasjon før full lokal/labkjøring.
