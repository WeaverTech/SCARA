# DRUK — Bambu P1S

Stan projektu: model SCARA_FRAME_V3 v25 i chwytak v3; robot w tej wersji niezbudowany. Pewność: ustawienia i kolejność z projektu, masy i czasy to obliczenie PrusaSlicer, żadnej części z tej listy nie wydrukowano próbnie. Lista części: [BOM.md](BOM.md).

Pliki: paczka STL (folder 1_Druk_v25), 01–20 i C1–C7; wszystkie zorientowane na stole i szczelne (siatki sprawdzone).

## Ustawienia
PETG, warstwa 0,2 mm, **5 ścian** (chwytak **4 ściany**), 30% wypełnienia (gyroid), podpory automatyczne (próg 40°). Nakładki palców z TPU. Plików nie obracać.
Masy i czasy: PrusaSlicer z podporami, nie Bambu Studio — przybliżone. Największy wymiar części to 145 mm, mieści się w 256 × 256 × 256 mm (obliczenie).

**Pytanie przed drukiem:** czy płyty (15, 16), mocowanie silnika Z (17) i uchwyty krańcówek (18–20) są już wydrukowane? Projekt tego nie rozstrzyga.

## Nie drukować ponownie i nie ruszać
- Ramię J1–J3 (AX2_BTM/TOP/CVR, AX3_BTM/TOP/CVR, Komponent13/14, Dociski) i przekładnia J1: wydrukowane wcześniej (według Macieja). Przed montażem sprawdzić komplet i że to wersje pełne, nie `_lekki` (w modelu widoczne pełne, `_lekki` ukryte — raport 07).
- Nie wiercić w wydrukowanych częściach przed pomiarem wtyczek J2/J3.
- Nic z `9_Archiwum_NIE_DRUKOWAC` (stare wózki v12–v14).

## Kolejność
| # | Plik | Szt. | g/szt. | Czas/szt. | Przed drukiem / po druku |
|---:|---|---:|---:|---|---|
| 1 | 08 Tuleja peszla | 1 | 0,5 | 3 min | peszel Ø13 w ręku; ma się lekko obracać |
| 2 | 09 Klips peszla | 1 | 0,2 | 1 min | |
| 3 | 07 Uchwyt peszla | 1 | 7,5 | 28 min | próba z peszlem |
| 4 | Prowadnik MakerWorld 209062, 55° | 15 + 2 | – | – | osobne pobranie; ustawienia wg autora (nie sprawdzone) |
| 5 | 05, 06 Listwy | 1 + 1 | 8,3 / 8,4 | 22 min | przymierzyć do AX2_TOP, klej dopiero potem |
| 6 | 15 Płyta dolna | 1 | 134,7 | 7 h 01 min | jeśli nie ma; po druku: 608, wałki, obejmy |
| 7 | 16 Płyta górna | 1 | 128,8 | 6 h 14 min | jeśli nie ma; po druku: wałki |
| 8 | 17 Mocowanie silnika Z | 1 | 53,6 | 2 h 42 min | jeśli nie ma; po druku: silnik, sprzęgło |
| 9 | 18 Uchwyt krańcówki J1 | 1 | 10,5 | 46 min | **brim** (podstawa 156 mm², wys. 61 mm); moduł krańcówki w ręku |
| 10 | 19 Uchwyt J2, 20 Kołek J2 | 1 + 1 | 5,8 / 0,7 | 20 / 8 min | jeśli nie ma |
| 11 | 03 Koło J2 60T | 1 | 36,9 | 2 h 10 min | tylko gdy rurka M10×1 i nakrętki są w ręku (otwór Ø10,2, nie pasuje do M8); po druku: 6808 i pasek |
| 12 | 04 Koło J3 60T | 1 | 36,6 | 2 h 11 min | 6808 i pasek; 4 otwory na wkładki |
| 13 | 02 Stopka ×4 | 4 | 21,7 | 1 h 01 min | |
| 14 | 10, 11 Pokrywy J2, J3; 12 Taca; 13 Klips ×2 | 1, 1, 1, 2 | 9,3 / 12,3 / 17,3 / 0,1 | 22 / 26 / 34 / 2 min | pokrywy dachem w dół, języki z podporami |
| 15 | 14 Nakładka śruby J1 | 1 | 0,2 | 1 min | |
| 16 | C1 kołnierz, C2 korpus, C3 pokrywa, C4 zębatka | po 1 | 21,3 / 28,3 / 9,0 / 1,6 | 1 h 05 / 1 h 19 / 25 / 14 min | dopiero po pomiarze MG90S i orczyka |
| 17 | C5 wózek szczęki, C6 palec, C7 nakładka (TPU) | po 2 | 4,0 / 7,5 / 0,6 | 17 / 49 / 4 min | jw. |
| 18 | 01 Wózek Z | 1 | 355,5 | 14 h 19 min | na końcu; SCS8UU przyłożone do rozstawu 24 × 18. Plik naprawiony, szczelny (domknięte 4 szczeliny ok. 0,02 mm, objętość bez zmian) — nie używać starszej kopii |

Podkładek 2 mm pod uszy serwa nie ma jako bryły w modelu: 2 sztuki zrobić lub kupić.

## Sumy (bez prowadnika)
| Grupa | Szt. | Masa | Czas |
|---|---:|---:|---|
| 01–14 | 18 | 580 g | 25 h 28 min |
| 15–20 | 6 | 334 g | 17 h 11 min |
| chwytak C1–C7 | 10 | 84 g | 5 h 23 min |
| **razem** | **34** | **999 g** | **48 h 02 min** |

Jeśli 15–20 są już wydrukowane: 665 g i 30 h 51 min.

## Czekają na pomiar
| Część | Potrzebny pomiar |
|---|---|
| pokrywa J1, komin J3 | wtyczki silników J2, J3: szer. × wys. × głęb. |
| uchwyty prowadnika (stały, ruchomy) | rozstaw otworów i strona mocowania końcówki wydrukowanego ogniwa |
