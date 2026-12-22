# Three.js 0.184.0

Niezmienione pliki z paczki npm `three@0.184.0` (licencja MIT, `LICENSE`), trzymane w repo, bo panel ma działać bez internetu. Tylko to, czego używa `../../view3d.mjs`: rdzeń, `GLTFLoader`, `OrbitControls` i ich zależności.

Aktualizacja: `npm pack three@<wersja>`, potem podmień te same pliki z `build/` i `examples/jsm/`. `package.json` jest tu tylko po to, żeby Node wczytał rdzeń w teście `webapp/tests/test_view3d.py`.
