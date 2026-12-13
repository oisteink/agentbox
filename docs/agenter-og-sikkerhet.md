# Hvordan AI agenter fungerer og hvor sikkerheten utfordres

En AI-agent bruker en språkmodell og verktøy til å løse oppgaver.
Plansjen viser delene, hva som sendes mellom dem, og hva tilgangene kan bety.

![Hvordan en AI-agent bruker språkmodellen og verktøy, og hvor sikkerhetsutfordringene oppstår](diagrams/agenter-og-sikkerhet.svg)

[Åpne SVG](diagrams/agenter-og-sikkerhet.svg) · [Åpne PNG](diagrams/agenter-og-sikkerhet.png) · [Mermaid-kilde](diagrams/agenter-og-sikkerhet.mmd)

<details>
<summary>Mermaid-kilde</summary>

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 1000}}}%%
flowchart TB
    U["👤 DU<br/>Gir en oppgave og<br/>bestemmer tilgangen"]
    A["⚙️ AGENTPROGRAMMET (HARNESS)<br/>Kan være en utvidelse (plugin) i en IDE<br/>Holder orden på oppgaven og<br/>utfører verktøyforespørsler"]
    M["🧠 SPRÅKMODELLEN · LLM<br/>Tolker informasjon og<br/>foreslår neste steg<br/>Kan kjøre hos en ekstern<br/>leverandør"]
    U -->|"Oppgave"| A
    A -->|"Resultat til deg"| U
    A -->|"Instruksjoner, samtale og<br/>resultater fra verktøy"| M
    M -->|"Svar eller forespørsel om<br/>å bruke et verktøy"| A
    subgraph T["🧰 VERKTØY OG PROGRAMMER"]
        W["🔎 WEBSØK<br/>Sender søkeord ut<br/>og henter treff"]
        B["🌐 NETTLESER<br/>Leser sider, klikker<br/>og fyller ut skjemaer"]
        S["💻 SHELL /<br/>KOMMANDOLINJE<br/>Starter programmer<br/>og kjører kommandoer"]
        I["🧩 IDE-VERKTØY<br/>F.eks. i VS Code<br/>Leser og endrer kode,<br/>henter feilmeldinger og kjører tester"]
        F["📁 FILER OG TJENESTER<br/>Leser dokumenter og bruker<br/>f.eks. e-post eller chat"]
    end
    A -->|"Bruker verktøy innenfor<br/>tilgangene den har"| T
    W -.-> RW["⚠️ Treff kan inneholde feil<br/>eller forsøk på å<br/>styre agenten."]
    B -.-> RB["⚠️ Innlogging kan gi tilgang<br/>til private opplysninger<br/>og handlinger på dine vegne."]
    S -.-> RS["⚠️ Kommandoer kan endre<br/>eller slette filer og<br/>installere programmer."]
    I -.-> RI["⚠️ Tilgang til prosjektet og<br/>handlinger i editoren avhenger<br/>av verktøy og rettigheter."]
    F -.-> RF["⚠️ Opplysninger kan bli lest,<br/>endret eller slettet."]
    L["⚠️ FELLES RISIKO: INFORMASJONSLEKKASJE<br/>Alle verktøy som kan sende data ut, kan lekke opplysninger.<br/>For eksempel via søkeord, nettskjemaer, GitHub, forum, e-post eller filopplasting.<br/>Modellen ber om handlingen. Agentprogrammet utfører den hvis tilgangene tillater det."]
    RW ~~~ L
    RB ~~~ L
    RS ~~~ L
    RI ~~~ L
    RF ~~~ L
    classDef main fill:#e8effa,stroke:#41638c,color:#172b45
    classDef tool fill:#eef4ef,stroke:#577560,color:#203c29
    classDef risk fill:#fff3df,stroke:#a97825,color:#583d12
    class U,A,M main
    class W,B,S,I,F tool
    class RW,RB,RS,RI,RF,L risk
    style T fill:#f5f5f5,stroke:none
```

</details>

**I en kodeeditor:** Agentprogrammet, også kalt *harness*, kan være en utvidelse
(plugin) i et utviklingsmiljø (IDE), som VS Code. Utvidelsen kobler språkmodellen
til verktøy som kan lese og endre kode, hente feilmeldinger og kjøre tester.
Hvilke handlinger som er tilgjengelige, avhenger av utvidelsen og tilgangene.
Andre utvidelser kan levere verktøy til agenten uten selv å være agentprogrammet.

**Arbeidssløyfen:** Agenten bruker et verktøy → sender resultatet til modellen →
får forslag til neste steg. Dette kan gjentas mange ganger.

**Felles risiko for verktøyene:** Informasjon kan lekke gjennom søkeord,
nettskjemaer, publisering på GitHub eller forum, meldinger og filopplasting.
Tilgang til fortrolig informasjon kombinert med muligheten til å sende den ut
gjør lekkasje mulig.

**Sikkerheten avhenger av hva agenten kan lese, hvor den kan sende informasjon,
og hvilke handlinger den har lov til å utføre.**

SVG og PNG kan genereres fra Mermaid-kilden med Mermaid CLI:

```sh
mmdc -i docs/diagrams/agenter-og-sikkerhet.mmd -o docs/diagrams/agenter-og-sikkerhet.svg -b white
mmdc -i docs/diagrams/agenter-og-sikkerhet.mmd -o docs/diagrams/agenter-og-sikkerhet.png -b white -s 2
```
