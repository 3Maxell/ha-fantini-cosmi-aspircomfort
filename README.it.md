# Fantini Cosmi AspirComfort per Home Assistant

*[Read in English](README.md)*

Controllo locale delle **VMC Fantini Cosmi AspirComfort** da Home Assistant,
in **Modbus RTU (RS485)**. Niente cloud, niente gateway: basta un adattatore
USB–RS485 collegato ai morsetti Modbus della macchina.

Provata su una **AspirComfort PRO 550dH (AP20062)**, venduta anche da
Proterimex come **Aria Fresh S**. In quell'impianto ha preso il posto del
gateway **Setecna** UGW8 come master Modbus. Altri modelli AspirComfort con la
stessa elettronica probabilmente funzionano: fateci sapere.

> **Progetto non ufficiale.** Non affiliato né supportato da Fantini Cosmi,
> Proterimex o Setecna. La mappa dei registri è stata ricavata osservando il
> bus e con prove dirette (vedi [docs/registers.md](docs/registers.md)).
> Uso a proprio rischio.
>
> **Fantini Cosmi**: se volete dare una mano (una mappa ufficiale dei registri
> renderebbe l'integrazione più sicura per tutti), aprite pure una issue.

## Cosa fa

| Entità | Funzione |
|---|---|
| Ventilatore | Acceso/spento, preset *bassa / media / alta* (velocità configurabili) |
| Velocità immissione, Velocità estrazione | Ogni ventilatore separatamente (10–100 %) |
| Temperature | Aria ripresa, aria esterna, aria espulsione, acqua batteria |
| Velocità reali | Velocità effettive di immissione ed estrazione |
| Integrazione idronica | Tiene aperta la valvola dell'acqua e ricircola l'aria di casa sulla batteria |
| Deumidificazione | Disattivata di default: vedi l'avvertenza sotto |
| Set invernale / estivo | Set ambiente STH / STC |
| Allarme, Allarmi attivi | Bit di allarme decodificati come codici AL |
| Richiesta acqua (AL04) | La macchina vuole acqua calda in batteria |
| Estrazione in pausa | La macchina ha fermato da sé l'estrazione (ciclo interno periodico) |

`aspircomfort.set_speeds` imposta immissione ed estrazione (in %) con un solo
comando, per le automazioni che scelgono le velocità da sé invece dei preset.

Azioni per esplorare la macchina: `aspircomfort.read_registers` (restituisce i
valori) e `aspircomfort.write_register`. *Scarica diagnostica* nella pagina del
dispositivo salva tutti i registri letti.

## Hardware

* Un adattatore USB–RS485 qualsiasi (provato con uno basato su CH340).
* A/B ai morsetti Modbus della macchina; 9600 baud, **8E1** sulla macchina
  provata (il manuale dice 8N1: si sceglie nella configurazione).
* **Home Assistant deve essere l'unico master sul bus.** Scollegate ogni altro
  controllore (gateway Setecna, pannelli che fanno da master…): due master
  sulla stessa linea RS485 si disturbano a vicenda.

## Installazione

### HACS (repository personalizzato)

1. HACS → ⋮ → *Repository personalizzati* → URL di questo repository, tipo *Integrazione*.
2. Installate **Fantini Cosmi AspirComfort** e riavviate Home Assistant.
3. *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Fantini Cosmi AspirComfort*.

### A mano

Copiate `custom_components/aspircomfort` nella cartella
`config/custom_components` e riavviate Home Assistant.

## Configurazione

Scegliete la porta seriale (meglio il nome `/dev/serial/by-id/...`),
l'indirizzo slave (di solito 1), velocità, parità e bit di stop. In
*Configura* si cambiano l'intervallo di lettura (15 s) e le velocità dei tre preset.

Se usavate l'integrazione `modbus:` in YAML sulla stessa porta, toglietela
prima: la porta può usarla un solo programma.

## Limiti noti

* Umidità, stato compressore e valvola, ore filtri: registri non ancora trovati.
* La deumidifica d'inverno con acqua calda in batteria ha fatto scattare
  l'alta pressione del compressore (AL12) durante le prove.
* I nomi degli allarmi vengono dal manuale; AL23 non è documentato.

## Contribuire

Scoperte sui registri, prove su altri modelli e traduzioni sono benvenute.
Allegate la diagnostica scaricata e indicate il modello.

## Licenza

MIT
