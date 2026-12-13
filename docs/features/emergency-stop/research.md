# Research

Status: krav og eksisterende kode kartlegges. Kandidater, ikke vedtatt løsning.
Ingen nødstopp-probe gjennomført ennå.

Eksisterende grunnlag:
- Control.dispatch tar global flock før proxy stop/stop. Imagebygg holder samme
  lås opptil 900s. Session-kommandoer slipper låsen etter bekreftet exec-launch.
- #11 har generation/agent/prosessidentitet, delt latch og separat launch-intent.
  Intent overlever stop; ukjent backendutfall sperrer restart av samme ID.
- DockerCLI-terminate beviser ikke at en allerede hijacket exec er kansellert.
  Metadata må derfor ikke brukes som bevis for fysisk stans.
- Installer bygger proxy bare hvis tag mangler. Den installerer kode før bygg.
  Proxyimage-tag brukes ved create_proxy; gamle stoppede proxyer kan erstattes
  med samme apply-mekanisme uten å slette agentlaget.

Spørsmål/kandidater til primærkilder og avgrensede VM-prober:
1. Docker rm --force uten global lås og en separat epoch/tombstone gir enkel
   vanlig stans. Kartlegg hva som skjer med pending backend-start og daemon som
   ikke svarer. Bare pre/post-sjekk kan gi et vindu før en sen start ryddes.
2. Direkte pidfd-signal mot verifisert container-PID kan omgå treg daemon for
   eksisterende prosesser. Undersøk PID-namespace, UID/CAP_KILL og kernelgrenser;
   dette alene sperrer ikke sen oppstart. Ikke anta rå Docker-PID er host-PID.
3. Dedikerte, registrerte cgroup-foreldre for agent/proxy kan gi en fysisk
   freeze/kill-brems også for senere barn fra pending startup. Undersøk cgroup2
   freeze/kill, delegert filrettighet og systemd/Docker cgroup-parent på faktisk
   rootless lab. Kritisk: om systemd thaw-er en allerede frossen slice ved ny
   scope-start. Ingen ny tjenesteprosess eller permanent agentbox.service ønskes.
4. En privat epoch før/etter startup-mutasjoner og før global låseventing kan
   avbryte gamle forespørsler. Registry må være synlig før siste tillatelsessjekk,
   slik at force ser alt som kan starte. Force-sperre må overleve cleanup.
   Watcher må ikke miste rask brakeduty bak en lang global flock.
5. Persistent normal restart kan beholde samme CID/cgroup-parent. Unknown
   backend må ikke føre til automatisk sletting av persistent lag eller naiv
   unfreeze. Følg fysisk identitet/boot-ID; ikke innfør historiske statekonverteringer.
6. Gjenbruk tars inputdigest for installasjonseid proxykontekst. Label på bygget
   image gjør ekstra byggdatabase unødvendig. Docker oppdaterer tag ved vellykket
   bygg og lar gamle containere beholde gammel ID; verifiser installer/scenarier.

Kildene, faktiske plattformdata/prober og alternativer lagres før plan låses.
Velg minste mekanisme som faktisk oppfyller no-resurrection og rask brems;
unngå ny generell daemon/kø eller løsninger som krever ekstra vertsprivilegier.

## Primærkilder og uavklarte konsekvenser

- Kernelens cgroup2-dokumentasjon beskriver hierarkisk freeze, frozen/populated-
  observasjon og rekursiv SIGKILL med cgroup.kill. Dette er muligheter, ikke
  prøvd Agentbox-stans: https://docs.kernel.org/admin-guide/cgroup-v2.html
- Systemd krever én forvalter av cgroup-attributter. Slice-enheter kan ikke
  delegeres; vi skal ikke skrive rå attributter i systemd-eide slices. Bruk
  understøttet D-Bus/systemctl for slike enheter, eller en korrekt delegert
  del. Kilde: https://systemd.io/CGROUP_DELEGATION/
- Docker støtter cgroup-parent, men samspillet med rootless/systemd og en
  frossen parent må prøves; flagget alene er ikke bevis:
  https://docs.docker.com/reference/cli/docker/container/run/#cgroup-parent
- Freedesktop sin man-side kunne ikke hentes (timeout). Les installert man/
  systemd sin egen kilde for FreezeUnit/KillUnit/implicit thaw. Kritisk å
  undersøke hva som skjer når en ny scope startes under frossen slice.

Rå sysfs-skriving til en systemd-eid slice velges ikke uten korrekt eierskap;
probe skal undersøke den støttede managerinngangen. Systemd-/Dockerprober
foregår bare i disponibel VM. Ingen ny statisk tjeneste foreslås.
