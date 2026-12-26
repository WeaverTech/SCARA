# Geometria robota — jak jej używać

Plik [`config/geometria_robota.yaml`](../config/geometria_robota.yaml) jest jedynym źródłem danych mechanicznych dla oprogramowania. Opisuje mechanikę z modelu Fusion `SCARA_FRAME_V3` (przeprojektowana oś Z z trzema wałkami i śrubą T8x8, ramię z kołami pasowymi 60/16 na J2 i J3).

## Podział pracy

- **Czat projektowy (Claude + Fusion)** zmienia mechanikę i aktualizuje YAML. Każda zmiana to osobny commit z opisem, co się zmieniło i dlaczego.
- **Agent od software (Claude Code)** czyta YAML i przenosi wartości do `src/main/config.h`, `sim/`, `webapp/` i `ros2/`. Nie zmienia YAML z własnej inicjatywy.
- Gdy agentowi brakuje danej albo coś się nie zgadza, dopisuje pytanie do [`pytania_geometria.md`](pytania_geometria.md) i pracuje dalej na bezpiecznym założeniu, oznaczonym w kodzie komentarzem `// TODO geometria Pn`.

## Zasady

1. Nie wpisuj liczb mechanicznych na sztywno w nowym kodzie bez odwołania do pola z YAML (komentarz z nazwą pola wystarczy w `config.h`).
2. Pole `zrodlo` mówi, jak pewna jest wartość. `model` i `obliczenie` to nie pomiar; dopóki nie ma pomiaru, limity programowe trzymaj z zapasem.
3. Uwaga na znak kąta J2: w modelu dodatni obrót J2 jest zgodny z ruchem wskazówek zegara (patrząc z góry), odwrotnie niż J1.
4. Po pobraniu nowej wersji YAML sprawdź pole `wersja` i opis ostatniego commitu tego pliku (`git log -p config/geometria_robota.yaml`).

## Relacja do starszych dokumentów

`cad/v1/` i `cad/v2/` opisują wcześniejszy stan (L1 ≈ 170 mm, propozycja osi Z z wałkami 12 mm, J2 14:1). Dla nowej mechaniki obowiązuje YAML. Limity, przełożenia i kolizje (YAML, wersja 4, bez zmian w wersji 5) są przeniesione do `config.h`, `sim/scara.urdf` i (przez `webapp/backend/geometry.py`) do kodu Pythona.
