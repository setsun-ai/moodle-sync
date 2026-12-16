# Zmiany

🇬🇧 [English](CHANGELOG.md)

## 1.15.1 (2026-12)

- **Poprawka (filtr kursów AI i plan studiów):** `/menu` → **🧠 AI** → **📚 Kursy** oraz przycisk **📅 Ten semestr** wyznaczają teraz dokładnie te same nazwy folderów, których używa `files.py` (nadpisania z `courses.json`, nazwy przedmiotów z planu ECTS i kursy dzielone między semestry), co usuwa duplikaty na liście i naprawia ciche odrzucanie plików (`course_filtered`) podczas synchronizacji.
- **Poprawka (przecinki i znaki specjalne w listach kursów `.env`):** nazwy kursów zawierające przecinki, cudzysłowy, `#` lub `$` zapisują się bezpiecznie jako lista JSON zgodna z `python-dotenv` w `AI_COURSE_WHITELIST` / `AI_COURSE_BLACKLIST` zamiast ciąć nazwę na kawałki po `,` (z pełną kompatybilnością dla ręcznych list po przecinku).
- **Poprawka (liczby rzymskie w filtrze kursów):** końcówki z liczbami rzymskimi (np. `Przedmiot I` vs `Przedmiot II`) nie dopasowują się już błędnie między semestrami.
- **Poprawka (pojedynczy `/sync` kursu):** ręczne `/sync` wybranego kursu w bocie uruchamia teraz krok propozycji AI między `download` a `upload`, gdy `AI_ENABLED=1` (dzięki czemu propozycje nie giną przy `KEEP_LOCAL=0`).

## 1.15.0 (2026-12)

- 🔌 **Asystent AI dla wielu dostawców (samo `requests`, zero dodatkowych SDK):** przełączaj między **Anthropic**, **Google Gemini** (nagłówek `x-goog-api-key`, nigdy `?key=` w URL), **OpenAI**, **OpenRouter**, **Groq**, **Ollama** (lokalnie za darmo, bez klucza API) oraz dowolnym endpointem **Custom** (`AI_BASE_URL`). Dotychczasowe `.env` z samym `ANTHROPIC_API_KEY` automatycznie wykrywa Anthropic bez ręcznych zmian.
- **Przełącznik dostawcy w Telegramie i uniwersalne karty:** `/menu` → **🧠 AI** → **🔌 Dostawca ▸** zmienia `AI_PROVIDER` w tej samej wiadomości (`✅` aktywny, `🔑` klucz w `.env`, `⚪` brak klucza, `🏠` lokalny) i wskazuje dokładną brakującą zmienną `.env`. Karty propozycji mają uniwersalne przyciski **⚡ Szybki** / **🧠 Dokładny** (ze wsteczną kompatybilnością ze starymi callbackami Haiku/Sonnet) oraz pokazują aktywny model i tryb dostawcy.
- **Budżety per dostawca, limity dzienne i obsługa HTTP 429:** `ai_state.db` zapisuje zużycie z podziałem na dostawcę (z migracją starszych wpisów jako `anthropic`). Dodano limity kwotowe per dostawca (`*_BUDGET_USD`), opcjonalny limit dzienny (`AI_DAILY_LIMIT`), tryb darmowego tieru dla Gemini/Groq, tryb lokalny dla Ollama, obsługę modeli spoza cennika (`koszt nieznany`) oraz bezpieczną obsługę HTTP 429 bez psucia karty.
- **Poprawka (Python 3.10/3.11):** podkomendy `ai` (`status`, `on`, `off`, `scan`, `poll`) rozbito na zagnieżdżone subparsery, dzięki czemu `ai scan --dry-run <ścieżka>` działa identycznie w Pythonie 3.10–3.14.
- **Dokumentacja:** dodano przewodnik [Asystent AI](docs/pl/ai.md) ([EN](docs/en/ai.md)) oraz gotowe presety w `.env.example`.

## 1.14.0 (2026-12)

- 🧠 **Opcjonalny asystent AI do materiałów ze studiów (Claude API + zatwierdzanie na Telegramie), domyślnie wyłączony (`AI_ENABLED=0`):** analizuje wyłącznie nowo pobrane pliki dopiero po jawnym kliknięciu w Telegramie, nigdy nie modyfikuje oryginałów i zapisuje opracowania w `<kurs>/ai-notes/*.ai.md`.
- **Darmowy lokalny Etap 0:** deduplikacja po SHA-256 w `ai_state.db` (z kopią zapasową i `restore` obok `state.json`), auto-skip sylabusów/archiwów/mediów/DOCX/samodzielnych tabel/plików roboczych, lokalne ekstraktory (PDF, PPTX, IPYNB z wycięciem ciężkich obrazków base64, PY oraz metryczka sąsiednich plików CSV/TSV/XLSX), ostrzeżenie o skanie, bezpiecznik rozmiaru (`AI_MAX_PAGES`, `AI_MAX_CHARS`) oraz estymacja tokenów i kosztu (Haiku vs Sonnet).
- **5 trybów w zwięzłym stylu „light transparent”:** Notatki, Workflow projektu/labów (z dwustopniowym Spisem opcji przy wielu tematach), Rozwiązania zadań (dzielone na paczki powyżej 8 zadań), Ćwiczenia z angielskiego (z twardą regułą braku źródła) oraz Mapa notebooka/kodu.
- **Menu bota `/menu` → 🧠 AI i kontrola HITL:** podmenu edytowane w miejscu z przełącznikiem WŁ/WYŁ, licznikiem budżetu USD (`AI_BUDGET_USD`), ostrzeżeniem o braku `ANTHROPIC_API_KEY`, ekranem kursów z numerowaną listą pełnych nazw i akcjami zbiorczymi (*Wszystkie*, *Ten semestr*, *Odznacz*), kartami propozycji z wyborem modelu (Haiku/Sonnet), doprecyzowaniem przez Reply (np. `tylko strony 12-25`), zwrotem TL;DR + załącznika `.ai.md` oraz pełnym wsparciem `KEEP_LOCAL=0` (tymczasowy cache w SQLite + fallback `rclone copyto` + natychmiastowy upload na Drive).
- **CLI i `--dry-run`:** `python -m moodle_sync ai <status|on|off|scan|poll>`, `ai scan --dry-run [--dir ŚCIEŻKA]` (działa także przy pustym `DOWNLOAD_DIR` przez `state.json` / `rclone lsf`) oraz flagi `run --ai` / `run --no-ai`.

## 1.13.3 (2026-11)

- **Kafelki mieszczą się na telefonie.** „⚙️ Ustawienia” w rzędzie po trzy w /menu wyglądało jak „U…ienia”. Tuż przed wysłaniem wiadomości rząd przycisków, który się nie mieści, dzieli się teraz na kilka rzędów (ta sama kolejność, nic nie znika), a pojedynczy za długi przycisk (długa nazwa kursu) jest skracany w środku – początek i koniec zostają. Jedna reguła dla każdego menu i powiadomienia: 42 znaki na rząd, emoji liczone podwójnie.

## 1.13.2 (2026-11)

- **Poprawka: `upload --cleanup --yes` z wiersza poleceń czeka na trwającą synchronizację.** Wcześniej usuwało pliki i nadpisywało `state.json` obok zaplanowanej synchronizacji, co mogło zgubić wpisy (pliki pobrane i ogłoszone drugi raz). Teraz pisze, że trwa inne uruchomienie, i kończy – tak jak /porzadki w bocie.
- **Poprawka: porządki nie zgłaszają usunięć, które się nie udały.** Gdy rclone nie zdoła usunąć, przenieść albo scalić plików w chmurze, licznik ich nie wlicza i dostajesz ostrzeżenie (szczegóły w logu i w /bledy); polecenie kończy się kodem 1.

## 1.13.1 (2026-10)

- Menu pod **/** ma tylko `/menu` i `/pomoc` – cała reszta to kafelki. Wpisane komendy dalej działają.
- Po `/menu` każda odpowiedź ma **↩️ Menu**, także wiadomości rozpoczynające rozmowę pod nim, więc nie trzeba wysyłać `/menu` drugi raz. Wpisanie innej komendy je zamyka.
- 🛠 Serwis → **🆕 Aktualizacja**: zainstaluj najnowszą wersję albo wróć do poprzedniej, po jeszcze jednym kliknięciu; bot restartuje się jak po `/update`.
- Poprawka: wyłączenie kalendarza kursu (albo ukrycie kursu) usuwało jego wydarzenia dopiero przy kolejnej synchronizacji z timera, do 15 minut później, a bot o tym nie mówił. Teraz bot od razu synchronizuje kalendarz Google tego Moodle i mówi, kiedy skończył. Dla drugiego Moodle (`OTHER_SITES`) działa na jego folderze danych.

## 1.13.0 (2026-10)

- 🎛️ **Ustawienia kursów:** każdy kurs może mieć osobno włączone albo wyciszone powiadomienia o *materiałach*, *ogłoszeniach*, *ocenach*, *zmianach terminów* i *przypomnienia*, a jego *terminy* i *zajęcia* mogą trafiać do kalendarzy Google albo nie. W bocie: `/ustawienia` → **📘 Ustawienia kursów** albo `/kursy` → kurs → **⚙️ Ustawienia kursu**; **🔕 Wycisz cały kurs** jednym kliknięciem. Pliki dalej się pobierają, a to, o co pytasz (`/terminy`, `/dzis`, `/kursy`, podsumowanie tygodnia), dalej pokazuje każdy kurs. Kalendarz wyłączony dla kursu usuwa jego wydarzenia; po ponownym włączeniu wracają bez powiadomienia o „nowych terminach”.
- **🔕 Wycisz to z tego kursu** pod powiadomieniami o ogłoszeniach i ocenach (także z drugiego Moodle).
- `courses.json` → `"mute"`: to samo według fragmentu nazwy kursu, dla instalacji bez bota (`{"Piaskownica": "all"}`).
- **`/menu`** (i `/start`): wszystko jako kafelki w jednej wiadomości – 📅 📚 🎓 📘 🗓 🔎 ✋ ⚙️ oraz 🗂 Studia ▸ i 🛠 Serwis ▸. Kafelki otwierają się w miejscu, ↩️ Menu wraca; oddawanie i forum pojawiają się przy `MOODLE_ACTIONS=1`, Studia przy planie studiów.
- Krótsze menu komend pod **/**: 10 komend na co dzień zamiast 23. Każda komenda dalej działa po wpisaniu, a `/pomoc` pokazuje je w grupach.
- 📨 **Pliki na czat** (dla kursu, domyślnie wyłączone): nowe pliki kursu przychodzą na czat Telegrama jako dokumenty, bez klikania ⬇️ – do 10 na synchronizację, do 50 MB każdy. `/ustawienia` → **📨 Nowe pliki na czat: wszystkie kursy** (`AUTOSEND_FILES=1`) włącza je dla wszystkich kursów. Wysyła sama synchronizacja, proces bota niepotrzebny.
- 🙈 **Ukryte kursy**, jak *Ukryj z panelu* na eNauczaniu – a kurs ukryty tam jest ukryty i tutaj. `/kursy` → kurs → **🙈 Ukryj kurs** / **👁 Pokaż kurs**; `/kursy` pokazuje aktualne kursy i **🙈 Ukryte (N)**. Ukryty kurs się nie synchronizuje (pliki, kalendarz, ogłoszenia, oceny, przypomnienia) i znika z `/dzis` i `/terminy`; `/sync` → **🙈 Pliki z ukrytych kursów** pobiera je na żądanie. Przy `MOODLE_ACTIONS=1` ukrycie w bocie ukrywa kurs też na panelu Moodle. **Uwaga:** kursy, które już ukryłeś w Moodle, po tej aktualizacji przestają się synchronizować.
- `/sync` → **🔄 Aktualne** (wcześniej *Wszystko*): kursy, które nie są ukryte, tak jak robi to timer.
- `course_settings.json` trafia do kopii w chmurze razem z `state.json` i wraca przez `restore`.

## 1.12.0 (2026-10)

- `/terminy`, `/nowe` i `/oceny` obejmują też drugi Moodle (`OTHER_SITES`): jedna lista posortowana według czasu, jego pozycje z dopiskiem „UG · ”. Gdy tamten serwer nie odpowiada, reszta i tak się pokazuje, z krótką informacją.
- ⏰ Przypomnienia: o zadaniu albo quizie, którego jeszcze nie oddałeś, 24 h i 3 h przed terminem (`REMIND_HOURS`, `NOTIFY_REMINDERS=0` wycisza). Nigdy o tym, co już oddane, każde przypomnienie raz.
- `/szukaj` (`/search`): znajdź pobrany plik po kursie albo nazwie na każdym Moodle, polskie znaki niepotrzebne, z przyciskami ⬇️.
- `QUIET_HOURS=23-7`: powiadomienia w tych godzinach przychodzą bez dźwięku (Telegram: wyciszona wiadomość, ntfy: niski priorytet).
- `NOTIFY_LABEL=1`: `[SITE_LABEL]` przed tytułem powiadomień, dla drugiego Moodle na tym samym czacie.
- Jedno podsumowanie tygodnia dla wszystkich Moodle: podsumowanie pierwszej kopii obejmuje `OTHER_SITES` (w drugiej kopii ustaw `NOTIFY_SUMMARY=0`).
- `/status` i `/bledy` pokazują też ostatni przebieg drugiego Moodle.
- `/ustawienia` (`/settings`) w bocie: włączaj i wyciszaj rodzaje powiadomień, wybierz ciszę nocną i godziny przypomnień, także dla drugiego Moodle - bez SSH, zapisuje `.env`.
- `restore`: przywraca `state.json` i konfigurację kursów z kopii w chmurze po nowej karcie SD albo reinstalacji, więc nic nie jest pobierane ani ogłaszane drugi raz. Bez `--force` niczego nie nadpisuje, uszkodzoną kopię odrzuca.
- Powiadomienie, gdy na dysku z pobranymi plikami kończy się miejsce (poniżej `LOW_DISK_GB`, domyślnie 1 GB, raz dziennie), z podpowiedzią o `KEEP_LOCAL=0`.
- Poprawka: **⬇️ Pobierz** pod *Nowymi materiałami* z drugiego Moodle odpowiadało „nie śledzę już tego pliku” - bot szuka teraz pliku na każdym Moodle.

## 1.11.0 (2026-10)

- `/kursy` i `/dzis` pokazują też kursy drugiego Moodle (`OTHER_SITES`): bot pierwszej kopii na chwilę czyta `.env` i dane tamtej kopii. Jej kursy mają dopisek „UG · kurs”; gdy tamten serwer nie odpowiada, pozostałe kursy i tak się pokazują, z krótką informacją.
- Bot zapisuje w logu, gdy Telegram odrzuci menu komend (do tej pory po prostu zostawało stare).

## 1.10.0 (2026-10)

- `/pauza` (`/pause`) w bocie: wstrzymaj synchronizację na 1 dzień, 7 dni albo do odwołania i wznów ją. Wstrzymana kopia niczego nie pobiera, nie zmienia kalendarza i nie wysyła powiadomień; timer działa dalej (i wysyła sygnał do healthchecks), więc po wznowieniu najbliższa synchronizacja wszystko nadrobi. Z `OTHER_SITES` (foldery danych, po przecinku) bot pierwszej kopii wstrzymuje też drugi Moodle; `/status` pokazuje, co jest wstrzymane.

## 1.9.1 (2026-10)

- Serwer Moodle, który nie odpowiada (przekroczony czas, odmowa połączenia, HTTP 502/503/504), albo brak sieci są zgłaszane dopiero, gdy trwają 2 synchronizacje z rzędu - serwery uczelni często znikają na chwilę. Powiadomienie podaje serwer w jednym zdaniu zamiast tracebacku; pełny komunikat zostaje w `/bledy`.

## 1.9.0 (2026-10)

- *Nowe materiały* podają kurs: pliki są pogrupowane według kursów. Przy folderach semestrów powiadomienie (i `/nowe`) pokazywało zamiast kursu semestr.
- Przyciski **⬇️ Pobierz** pod *Nowymi materiałami* w Telegramie: bot wysyła Ci sam plik - przycisk dla każdego pliku (pierwszych 6) i *Pobierz wszystkie*. Z `DOWNLOAD_DIR` albo, przy `KEEP_LOCAL=0`, pobrany z chmury; powyżej limitu Telegrama (50 MB) dostajesz link do kopii na Dysku. `TELEGRAM_FILE_BUTTONS=0` je ukrywa (np. bez procesu bota).
- Bezpieczeństwo: wyjście kroku zakończonego błędem (zapisywane w `logs/` i wysyłane w powiadomieniach o błędach) oraz błędy healthchecks maskują teraz także dane dostępowe Telegrama, Discorda i SMTP oraz URL healthchecks, a nie tylko tokeny Moodle.
- Dokumentacja: dokładny opis kopii `state.json` w chmurze (bez danych logowania, ale z prywatnymi danymi, np. ocenami); w `PRIVACY.md` tabela dane / przechowywanie / retencja.

## 1.8.0 (2026-10)

- `/sync` pyta: 🔄 wszystko (jak timer) albo 📚 jeden kurs z listy - wtedy pobierane są tylko pliki tego kursu, a nowe trafiają do chmury. CLI: `download --course ID`.

## 1.7.0 (2026-10)

- `archive`: jednorazowa kopia starej strony Moodle, do której wchodzisz tylko przez przeglądarkę (logowanie uczelniane wydaje tokeny tylko dla nowej) - przez ciasteczko sesji przeglądarki, podawane niewidocznie i nigdzie niezapisywane. Kursy, sekcje, pliki zasobów, folderów, zadań (także twoje wysłane), stron i etykiet, w zwykłym układzie, potem kopiowane do folderu w chmurze; wznawia od miejsca, w którym skończył.

## 1.6.0 (2026-10)

- Pliki wysłane przez ciebie do zadań też trafiają do archiwum, do `Wyslane zadania/<zadanie>/` w folderze przedmiotu (sprawdzane co godzinę, bez powiadomienia). `SUBMITTED_FILES=0` wyłącza.

## 1.5.5 (2026-10)

- Nowy kurs w Moodle daje powiadomienie z folderem, do którego trafią jego pliki; gdy plan studiów nie ma do niego pasującego przedmiotu, wiadomość to mówi i odsyła do `/przypisz`.
- Nazwy przedmiotów zapisane w katalogu Wielkimi Literami Na Początku Słów dostają zwykłą pisownię, tak jak nazwy WIELKIMI LITERAMI („Zespołowy Projekt Badawczy I” -> „Zespołowy projekt badawczy I”); pliki przeniosą się przy najbliższej synchronizacji, bez bezpiecznika.
- `/status` pokazuje zainstalowaną wersję.

## 1.5.4 (2026-10)

- **`/porzadki` naprawia pliki, co do których stan i chmura się nie zgadzają:** gdy przeniesienie w chmurze się nie udało (błąd z duplikatami folderów, naprawiony w 1.5.0), moodle-sync uważał, że plik jest w nowym folderze, a on został w starym - stare foldery, których `/porzadki` nie widział. Teraz takie pliki są rozpoznawane po nazwie i folderze nad nimi i przenoszone na miejsce; pliki, których nie ma nigdzie, pobierają się ponownie z Moodle, bez powiadomienia „nowe materiały”.
- Kurs przypisany do całego modułu z jedną opcją („Język obcy I” -> „Język angielski I”) albo z jedną opcją wybraną w `/obieralne` trafia do folderu tej opcji - tego samego co jego karta.

## 1.5.3 (2026-10)

- Kurs z Moodle bez numeru części („Język angielski”) dopasowuje się teraz do swojej części planu („Język angielski I” albo „II”) według semestru, w którym się zaczął - wcześniej jego pliki zostawały w osobnym folderze obok folderu z kartą.
- Kurs dopasowany do części I serii, która ma ciąg dalszy (jeden kurs „Zespołowy projekt badawczy” dla części I i II), dzieli się automatycznie według dat plików, do opcji wybranych w `/obieralne`.
- Przy dopasowaniu wybrane obieralne wygrywają z alternatywami o tej samej nazwie. Pliki przeniosą się do poprawionych folderów przy najbliższej synchronizacji, bez bezpiecznika.

## 1.5.2 (2026-10)

- `/obieralne` to jedna wiadomość: krótka lista modułów (✅ wybrane, ❓ bez wyboru); moduł otwiera się w tej samej wiadomości, z ↩️ powrotem. Długie moduły mają strony ◀ ▶ – opcje powyżej 25. wcześniej się nie mieściły.

## 1.5.1 (2026-10)

- `/obieralne`: ✏️ zmienia nazwę folderu całego modułu - np. na nazwę kursu, który bierzesz na innej uczelni, żeby jego karta (`/karta`) trafiła obok jego plików.

## 1.5.0 (2026-10)

- **Naprawione: zdublowane foldery na Dysku Google.** Przenosiny szły po trzy naraz, a Dysk Google pozwala na kilka folderów o tej samej nazwie - trzy przenosiny do nowego folderu tworzyły go trzy razy („Język angielski” x3). Teraz foldery docelowe powstają po kolei, przed przenosinami. `/porzadki` znajduje też zdublowane foldery i je scala (`rclone dedupe`).
- **Czytelne błędy:** komunikaty rclone trafiają teraz do logu i do powiadomienia (wcześniej były tam tylko komendy), powiadomienie zaczyna się od linii z błędem, a `/bledy` (`/errors`) pokazuje ostatnią synchronizację krok po kroku z pełnym wynikiem kroków z błędem.
- **Bez fałszywego alarmu po świadomych zmianach:** aktualizacja, `/przypisz`, `/obieralne` albo `courses.json` przenoszące wiele plików wykonują się od razu z powiadomieniem „przeniesiono pliki”; bezpiecznik (z komunikatem wskazującym `/reorganize`) zostaje dla niewyjaśnionych przenosin, np. po zepsutym `.env`.
- **`/przypisz`:** przy każdym kursie data rozpoczęcia i liczba plików (dwa „Język angielski” da się rozróżnić), ✏️ zmienia nazwę folderu, ➕ dodaje kolejny semestr - jeden kurs Moodle dla dwóch przedmiotów, pliki dzielone według dat.
- **`/karta` (`/card`):** Twój link (PDF albo strona) do karty przedmiotu, którego nie ma w katalogu, np. kursu z innej uczelni.
- **Kalendarz:** zajęcia online dostają link do spotkania (Teams, Zoom, Meet, Webex, BigBlueButton…) w polu lokalizacji i na początku opisu.
- Czytelne nazwy zachowują nazwy własne („Język Python”); kreator jasno mówi, którą metodę logowania wybrać i co wpisać jako remote i folder w chmurze; dokumentacja: kalendarz Google dla drugiego Moodle.

## 1.4.0 (2026-10)

- **Foldery zawsze nazywają się jak w planie studiów:** przedmiot zapisany wielkimi literami dostaje czytelną nazwę („Laboratorium dyplomowe I”, „Modelowanie QSAR, QSPR”), a kursy z Moodle trafiają do tych folderów – koniec z osobnym folderem dla każdej pisowni z Moodle. Zmiana raz przenosi pliki (`/reorganize`).
- **`/przypisz` (`/assign`)**: każdy kurs z Moodle z jego folderem (✓ automatycznie, ✋ Twój wybór, ❓ brak); dotknij kursu, żeby przypisać go do dowolnego przedmiotu z dowolnego semestru, do całego modułu obieralnego (np. kurs z innej uczelni), do żadnego przedmiotu albo z powrotem automatycznie.
- **`/obieralne`**: opcje są ponumerowane i mają link do swojej karty przedmiotu – dziesięć opcji „Zespołowy projekt badawczy I” rozróżnisz po karcie; wybór zapisuje się po karcie. Nowa opcja „🌐 inna uczelnia” dla obieralnych spoza katalogu.

## 1.3.0 (2026-10)

- **Przedmioty obieralne:** plan studiów wie teraz, które przedmioty należą do którego modułu obieralnego. `/obieralne` (`/electives`) w bocie pokazuje każdy moduł z przełącznikiem przy każdym przedmiocie; wybrane dostają kartę i folder. Obieralny, do którego masz już kurs w Moodle, liczy się jako wybrany, a bot raz przypomina o modułach bez wyboru.
- **Przedmioty bez karty** w katalogu nie są już po cichu pomijane: `plan` je oznacza, a Ty dostajesz jedną wiadomość z ich listą (kolejną dopiero, gdy lista się zmieni).
- **Stare kopie po przenosinach:** `upload --cleanup` (i `/porzadki` w bocie) znajduje pliki, które zostały po nieudanym przeniesieniu do nowych folderów – ta sama nazwa i rozmiar co plik trzymany przez moodle-sync gdzie indziej – i po potwierdzeniu usuwa je lokalnie i w chmurze.
- **Drugi Moodle:** `courses.json` → `only` synchronizuje tylko wskazane kursy; dokumentacja pokazuje, jak uruchomić drugą kopię (np. jeden kurs międzyuczelniany) z osobnym folderem danych i timerem, do tego samego folderu w chmurze.

## 1.2.2 (2026-10)

- **Obecność bez „private tokenu”** (część uczelni go nie wydaje, a klucza nie da się zresetować): link albo zdjęcie QR dostaje przycisk „✋ Otwórz obecność” – jedno dotknięcie, logujesz się jak zwykle, a hasło z QR jest już w linku; `/obecnosc` pokazuje moduły obecności z Twoich kursów jako takie przyciski. Działa też bez `MOODLE_ACTIONS`.

## 1.2.1 (2026-10)

- Plany studiów pisane WIELKIMI LITERAMI nie dają już krzyczących folderów: przedmiot z kursem w Moodle zachowuje nazwę kursu, pozostałe dostają zwykłą pisownię („Otwarte bazy danych”).

## 1.2.0 (2026-10)

- **Moodle w Telegramie.** `/kursy` (`/courses`): kurs → sekcje → zawartość, każdy element z najprzydatniejszym linkiem – Twoją kopią pliku na Dysku (otwiera się tylko dla Ciebie), linkiem udostępnionym przez prowadzącego, linkami z etykiet albo aktywnością w Moodle. `/dzis` (`/today`): co pojawiło się dziś we wszystkich kursach, albo `/dzis wczoraj`, `/dzis 12.10`, z ◀ ▶ między dniami.
- **Oddawanie zadań** (z `MOODLE_ACTIONS=1`): wysyłasz botowi plik, wybierasz zadanie, bot sprawdza dozwolone formaty, rozmiar i to, czy oddanie da się jeszcze zmienić, nazywa plik jak zadanie (`SUBMISSION_NAME`, domyślnie `{assignment} {course} {student_id}`), pokazuje podsumowanie i wysyła dopiero po ✅. „Prześlij do oceny” to osobny przycisk.
- **Posty na forach** (`/forum`): kurs → forum → temat → treść → podgląd → ✅.
- **Obecność** (`/obecnosc`, `/attendance` albo wyślij link z QR / zdjęcie kodu QR): bot otwiera stronę obecności zalogowany jako Ty (autologowanie, jak aplikacja Moodle), pokazuje statusy dozwolone przez prowadzącego („Obecny” na górze) i wysyła wybrany dopiero po ✅; o hasło sesji pyta i od razu usuwa je z czatu. Wymaga `MOODLE_PRIVATE_TOKEN`, który zapisuje teraz `python -m moodle_sync token`.
- Wszystkie nowe komendy są w menu Telegrama. Domyślnie nadal tylko do odczytu: bez `MOODLE_ACTIONS=1` bot niczego w Moodle nie zmienia.

## 1.1.1 (2026-10)

- **Żadna uczelnia nie jest już wpisana na sztywno.** Adres katalogu ECTS to ustawienie (`STUDY_CATALOG` albo odczytany ze `STUDY_PLAN_URL`); `plan --search "nazwa" --catalog <adres>`; kreator konfiguracji pyta o niego.
- Dokumentacja i przykłady nie wymieniają już konkretnej uczelni; PRIVACY opisuje zapytania do katalogu.
- Lista zmian po polsku: ten plik.

## 1.1.0 (2026-10)

- **Foldery semestrów i karty przedmiotów.** Ustaw `STUDY_PLAN_URL` na swój kierunek w katalogu ECTS, a pliki trafią do `Semestr N/<przedmiot>/…`, z folderami nazwanymi jak przedmioty w planie studiów. Karta każdego przedmiotu (sylabus w PDF) pobiera się obok materiałów, jest sprawdzana co 30 dni, a o jej zmianie dostajesz powiadomienie. Przedmioty obowiązkowe dostają kartę, zanim pojawią się w Moodle; obieralne tylko wtedy, gdy masz ten kurs.
- Bez katalogu `STUDY_START=2025/2026-winter` numeruje semestry według dat rozpoczęcia kursów.
- `python -m moodle_sync plan` pokazuje semestry, przedmioty i kurs z Moodle, który trafia do każdego folderu; `plan --search "nazwa"` znajduje kierunek i jego specjalności; `plan --cards` pobiera karty od razu. Kreator konfiguracji ma na to opcjonalny krok.
- courses.json: `plan` (który to przedmiot) i `semester` (wymuszony semestr).
- Bot Telegram: `/plan` (semestry i przedmioty) i `/reorganize` (jednorazowe zatwierdzenie przeniesienia pobranych plików bez logowania się na Raspberry Pi).
- Włączenie nowego układu przenosi już pobrane pliki lokalnie i w chmurze, po jednorazowym `download --reorganize` (albo `/reorganize` w bocie). Gdy katalog nie działa, używany jest ostatnio zapisany plan; bez zapisanego planu nic nie jest przenoszone.

## 1.0.4 (2026-10)

- **`/update` w bocie Telegram**: pobiera najnowsze wydanie z GitHuba, uruchamia `pip install -r requirements.txt` tylko wtedy, gdy plik się zmienił, raz importuje nowy kod (selftest) i dopiero wtedy podmienia `moodle_sync/` i restartuje bota. `.env`, `courses.json`, `state.json`, tokeny Google i `downloads/` zostają nietknięte. Czeka, jeśli trwa synchronizacja, i żadna synchronizacja nie wystartuje w trakcie podmiany. Jeśli coś pójdzie nie tak, działa dalej stara wersja, a Ty widzisz błąd.
- **`/rollback`**: powrót do wersji sprzed ostatniego `/update` (zapisanej w `.update/previous`); drugi `/rollback` wraca do nowszej.
- Bot odświeża menu komend przy każdym starcie, więc nowe komendy pojawiają się bez `bot --setup`.
- Dla kopii rozpakowanych z archiwum wydania; w klonie git dalej używaj `git pull`.

## 1.0.3 (2026-09)

Wydanie porządkowe: bez zmian w działaniu.

- CI testuje każdą obsługiwaną wersję Pythona (3.10-3.14) na Linuksie oraz 3.10 i 3.14 na Windows i macOS.
- Dependabot co tydzień otwiera PR-y z aktualizacjami pakietów Pythona i GitHub Actions; workflowy używają `actions/checkout@v7` i `actions/setup-python@v7`.

## 1.0.2 (2026-09)

- **Kalendarz: koniec z podwójnymi kalendarzami.** Chwilowy błąd Google (wygasłe logowanie, 5xx) podczas sprawdzania kalendarzy był traktowany jak „kalendarz usunięty” i powstawał drugi kalendarz „<SITE_LABEL> – terminy”. Teraz kalendarz jest tworzony od nowa tylko wtedy, gdy Google naprawdę mówi, że go nie ma (404/410).
- **Kalendarz: ręcznie usunięty kalendarz jest odtwarzany w całości** przy następnym przebiegu. Wcześniej wracał dopiero po kolejnej zmianie w Moodle i tylko ze zmienionymi wydarzeniami. Odtworzenie nie wysyła powiadomień o „nowych terminach”.
- **Telegram:** długa wiadomość ucięta w środku znacznika lub encji HTML była odrzucana przez Telegram i ginęła. Teraz taka wiadomość dociera jako zwykły tekst.
- Bot Telegram przetrwa odpowiedź, która nie jest JSON-em (np. stronę błędu proxy), zamiast się zatrzymać.
- Wydania: wypchnięcie tagu wersji uruchamia testy i publikuje wydanie na GitHubie z opisem z tego pliku.

## 1.0.1 (2026-09)

- **Bezpiecznik:** jeśli zmiana ustawień przeniosłaby dużą część już pobranego archiwum, nic nie jest przenoszone ani pobierane, dopóki nie potwierdzisz tego przez `download --reorganize`. Powiadomienie o błędzie wyjaśnia dlaczego. Znalezione w praktyce: `LANGUAGE` zgubiło się w sklejonej linii `.env` i wszystkie foldery zaczęły zmieniać nazwy na angielskie.
- `doctor` pokazuje używany język i nazwy folderów oraz wykrywa zepsute linie `.env` (sklejone albo bez `=`).
- Nowa komenda `set KLUCZ WARTOŚĆ` do bezpiecznej zmiany `.env`. `.env` jest zawsze zapisywany z końcami linii LF.
- **Przeniesienia w chmurze są najpierw „bilansowane”.** Jedna lista folderu w chmurze, a potem tylko te przeniesienia, które są naprawdę potrzebne: już wykonane i tam-i-z-powrotem (A→B→A) nic nie kosztują, a łańcuchy się skracają. Działają po 3 naraz i zapisują postęp co 20 plików. Wcześniej przerwana reorganizacja oznaczała setki bezużytecznych wywołań rclone po ~8 s na Raspberry Pi, a „źródło nie istnieje” było błędnie ponawiane jako błąd.

## 1.0.0 (2026-09)

Pierwsze publiczne wydanie: uniwersalne narzędzie dla każdego Moodle.

- Pakiet Pythona `moodle_sync` z jednym CLI: `setup`, `doctor`, `run`, `token`, `download`, `upload`, `calendar`, `watch`, `courses`, `ics`, `bot`, `notify-test`.
- **Kreator konfiguracji:** rozpoznaje logowanie hasłem i przez SSO oraz zdobywa token (także przez `moodlemobile://`).
- **Pliki:** kategorie (Wykłady / Ćwiczenia / Laboratoria / Projekty / Inne) po polsku albo angielsku, własne reguły i nazwy w `courses.json`, automatyczne przenoszenie po zmianie reguł (lokalnie i w chmurze), bezpieczne nazwy plików dla Windows i Linuksa, limit rozmiaru.
- **Chmura:** rclone (Dysk Google, OneDrive, Dropbox...) albo po prostu folder synchronizowany przez aplikację; kopia `state.json`.
- **Kalendarz:** synchronizacja z Kalendarzem Google z ✅ dla oddanych prac, osobny kalendarz na zajęcia, powiadomienia o przesuniętych terminach; link subskrypcji `.ics` dla innych kalendarzy.
- **Obserwowanie:** ogłoszenia i oceny (z komentarzem prowadzącego), ograniczone tempo zapytań, bez zalewu powiadomień przy pierwszym przebiegu czy po dodaniu nowego forum.
- **Powiadomienia:** Telegram (z komendami), webhook Discord, ntfy, e-mail; wyciszanie według rodzaju; podsumowanie tygodnia; alarm healthchecks.io.
- **Uruchamianie:** ręczne skróty, Harmonogram zadań Windows, launchd na macOS, timer użytkownika na Linuksie, usługi systemd na Raspberry Pi / serwerze z automatycznymi aktualizacjami bezpieczeństwa.
- Interfejs i dokumentacja po polsku i angielsku, testy i CI na Windows, macOS i Linuksie.

## 0.x

Prywatne skrypty dla Moodle jednej uczelni, z których wyrósł ten projekt.
