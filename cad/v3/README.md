# Siatki 3D robota (Fusion `SCARA_FRAME_V3` v18)

Lekki model do wizualizacji i symulacji, podzielony na 5 części ruchomych. Razem ok. 58 tys. trójkątów (plus 4,5 tys. chwytak). Nie służy do druku ani do wymiarowania; liczby są w [`config/geometria_robota.yaml`](../../config/geometria_robota.yaml).

![Podgląd](podglad.png)

| Część | Co zawiera | Początek układu (X, Y) |
| --- | --- | --- |
| `rama` | profile, płyty, wałki, śruba, silnik Z | oś J1 |
| `wozek` | wózek Z, łożyska liniowe, przekładnia i silnik J1 | oś J1 |
| `czlon1` | ramię J1–J2 z silnikiem J2 | oś J1 |
| `czlon2` | ramię J2–J3 z silnikiem J3 | oś J2 |
| `j3` | koło wyjściowe J3 (miejsce na chwytak) | oś J3 |

- `glb/` – do przeglądarki: kolory i normalne, 1–8 siatek na część.
- `stl/` – do URDF, PyBullet i ROS: jedna siatka na część.
- `model.json` – lista plików i gabaryty.

## Składanie

Jednostki to **metry**, oś pionowa to **Z** (Three.js ma domyślnie Y, więc obróć cały zespół o −90° wokół X). X biegnie od kolumny w stronę ramienia. Każda część ma początek na wysokości z = 0 modelu, czyli na spodzie słupków, więc **nie dodawaj przesunięć w pionie między członami**.

```
rama   = I
wozek  = T(0, 0, Z)
czlon1 = wozek  · Rz(J1)
czlon2 = czlon1 · T(L1, 0, 0) · Rz(J2)
j3     = czlon2 · T(L2, 0, 0) · Rz(J3)
```

J1 i J2 są w konwencji firmware (dodatnio = przeciwnie do ruchu wskazówek zegara, patrząc z góry). Z jest w metrach względem pozycji 0 modelu, zakres −0,104…0,162. L1 = 0,13993, L2 = 0,14.

## Chwytak (osobne części, sekcja `narzedzie` w `model.json`)

| Część | Ruch |
| --- | --- |
| `chwytak_korpus` | sztywno z `j3` |
| `chwytak_szczeka_a` | przesuw o +X |
| `chwytak_szczeka_b` | przesuw o −X |

Początek układu to środek kołnierza J3, palce w stronę −Z. Szczęki w plikach są w pozycji zamkniętej (X = 0), rozstaw to 2·X, X od 0 do 0,020 m.

```
korpus    = j3 · T(0, 0, 0.20735) · Rz(90°)
szczeka_a = korpus · T(+X, 0, 0)
szczeka_b = korpus · T(−X, 0, 0)
```

## Uproszczenia

Części kupne (silniki, profile, łożyska, wałki) są odtworzone jako proste bryły o wymiarach z modelu. Wnętrze przekładni J1 zastępuje pełna bryła między płytami (część `wozek`) i walec wału wyjściowego (część `czlon1`, obraca się z ramieniem). Pominięte są śruby i nakrętki.
