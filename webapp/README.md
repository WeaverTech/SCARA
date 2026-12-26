# SCARA Web Control

Lokalna aplikacja webowa do sterowania robotem SCARA w stylu teach-pendant
(RC+): jog, pamiec punktow, budowanie i wykonywanie programow, wizualizacja 2D.

Polaczenie z robotem jest **przewodowe** - backend dziala na komputerze
podlaczonym kablem USB do Arduino Mega, a GUI otwierasz w przegladarce pod
`http://localhost:8000`. Wymaga firmware **SCARA-FW 2.6** (`../src/main/`).

## Uruchomienie

### Linux / macOS

```bash
cd webapp
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Windows (PowerShell)

```powershell
cd webapp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Nastepnie otworz [http://localhost:8000](http://localhost:8000), wybierz port
(np. `/dev/ttyACM0` lub `COM3`) i kliknij **Polacz**.

> **Praca bez sprzetu:** wybierz port `sim` - wbudowany symulator odpowiada
> identycznym protokolem co firmware i animuje ruch osi w czasie rzeczywistym. Port `sim-chwytak` to to samo z zalozonym chwytakiem.

## Polaczenie z Arduino (Windows)

Strona **nie** laczy sie z USB bezposrednio z przegladarki - robi to lokalny
backend (`pyserial`). Jesli wgranie przez Arduino IDE dziala, a **Polacz** na
stronie nie:

1. **Zamknij Serial Monitor** (i najlepiej samo Arduino IDE) - port COM jest
   wyłaczny; zajety port = blad `PORT_BUSY`.
2. Uruchom backend (`uvicorn …`) i otworz `http://127.0.0.1:8000` (nie plik
   `index.html` z dysku).
3. Kliknij **⟳**, wybierz **ten sam COM** co Tools → Port w IDE (nie `sim`).
4. Kliknij **Polacz**. W konsoli na dole powinny pojawic sie linie
   `READY SCARA-FW 2.6` oraz `OK PONG`.
5. Jesli widzisz `NO_RESPONSE`: wgraj ponownie `src/main/` (firmware 2.6),
   baud 115200, bez otwartego monitora szeregowego.

## Funkcje

- **Jog** osiowy (J1/J2/Z/TOOL, wzgledny - dziala tez przed homingiem)
  i kartezjanski (XY przez IK, zachowuje biezaca strone lokcia), wybor kroku.
- **Homing reczny** (praca bez krancowek): dojedz jogiem do pozycji
  krancowych (J1 = -106.5 st., J2 = 0 (ramie wyprostowane), Z = -105 mm) i kliknij "SET HOME" -
  biezaca pozycja staje sie pozycja odniesienia (komenda `SETHOME`,
  takze per-os). Nie ustawiaj J1 i J2 na
  krancowkach jednoczesnie (kolizja z wozkiem). Uwaga: jog przed homingiem nie ma limitow programowych.
- **Predkosc globalna** 10-100% (suwak, komenda `SPEED`).
- **Chwytak**: otworz/zamknij albo rozstaw szczek w mm (komendy `GRIP`, `JAW`). Plakietka
  "CHWYTAK" pokazuje, czy firmware ma limity dla zalozonego chwytaka (`GRIPPER_MOUNTED`);
  panel sprawdza wtedy punkty i programy z tymi samymi limitami.
- **Pamiec punktow**: Teach z biezacej pozycji, Go/Go-liniowy, punkty widoczne
  na wizualizacji; zapis w `data/points.json`.
- **Programy**: lista krokow (ruch joint/liniowy do punktu, dojazd z gory na zadanej wysokosci, Z, TOOL, gripper,
  czekaj) + liczba powtorzen; Run/Pauza/Wznow/Stop z podswietlaniem kroku;
  zapis w `data/programs.json`. Caly program jest sprawdzany przy zapisie (punkty, zakresy)
  i przed startem (takze kolizje na trasie z biezacej pozycji).
- **Orientacja narzedzia**: przelacznik przy jogu XY oraz ustawienie w kazdym kroku ruchu
  programu (TOOL jak w punkcie, utrzymaj, orientacja z punktu, zadany kat). TOOL kompensuje
  wtedy J1 + J2 przez caly ruch. Starsze programy dzialaja bez zmian.
- **Interpolacja liniowa**: cala trasa sprawdzana co 2 mm przed startem (zasieg, limity
  stawow, strefy kolizji) i dzielona na mozliwie dlugie segmenty, z odchylka toru do 0.2 mm.
- **Widok 3D** (Three.js z `frontend/vendor/three`, dziala bez internetu): siatki z
  `cad/v3/glb` przez backend, slad koncowki, zapisane punkty, obrot i przyblizanie
  mysza, reset kamery. Klatka powstaje tylko przy zmianie. Bez bazowania robot jest
  polprzezroczysty z ostrzezeniem. Gdy WebGL nie dziala, zostaje widok 2D.
- **Wizualizacja 2D** na zywo: ramie, obszar roboczy, strefa wykluczenia,
  punkty, slad TCP (polling STATUS ~10 Hz przez WebSocket).
- **Bezpieczenstwo**: STOP (rampa, takze klawisz Esc) i E-STOP (odciecie J1, J2 i TOOL, Z zostaje pod pradem, wymagany
  ponowny HOME) zawsze widoczne, dzialaja od razu takze w trakcie programu, ruchu
  liniowego i homingu; po E-STOP przycisk "Zalacz silniki" pozwala odjechac jogiem; blokada ruchow przed homingiem.
- **Dostep**: panel przyjmuje zadania tylko z wlasnej strony, otwartej przez `localhost`,
  adres IP albo nazwe lokalna. Obca strona w tej samej przegladarce nie ruszy robotem.
- **Konsola**: podglad surowej komunikacji + reczne komendy.

## Architektura

```
przegladarka (frontend/)  --HTTP/WS-->  FastAPI (backend/)  --USB-->  Arduino
```

| Modul | Rola |
| --- | --- |
| `backend/main.py` | REST API + WebSocket + serwowanie frontendu |
| `backend/robot_manager.py` | watki: reader / poller STATUS / runner programow |
| `backend/transport.py` | port szeregowy (pyserial) + symulator protokolu |
| `backend/interpolation.py` | segmentacja trasy liniowej + walidacja |
| `backend/geometry.py` | wczytuje `config/geometria_robota.yaml` |
| `backend/kinematics_mm.py` | FK/IK w mm, zgodne 1:1 z firmware |
| `backend/storage.py` | punkty i programy w JSON (`data/`) |
| `frontend/` | GUI: HTML + vanilla JS + canvas |

## Testy

```bash
python3 -m pytest tests/ -q
```

Testy pokrywaja: FK/IK, interpolacje (segmentacja, odrzucanie tras
nieosiagalnych), storage, symulator protokolu oraz pelny cykl programu
(move -> grip -> move liniowy -> grip -> wait) na symulatorze.
