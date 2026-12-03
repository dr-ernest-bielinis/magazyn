"use strict";
/* Magazyn: names and sources in both languages. Every pair is [Polish, English]. */
const NAMES = {
  dept: {
    FOODS_1: ["Żywność 1", "Foods 1"], FOODS_2: ["Żywność 2", "Foods 2"], FOODS_3: ["Żywność 3", "Foods 3"],
    HOBBIES_1: ["Hobby 1", "Hobbies 1"], HOBBIES_2: ["Hobby 2", "Hobbies 2"],
    HOUSEHOLD_1: ["Dom 1", "Household 1"], HOUSEHOLD_2: ["Dom 2", "Household 2"],
  },
  event: {
    "SuperBowl": ["Super Bowl", "Super Bowl"], "ValentinesDay": ["Walentynki", "Valentine's Day"],
    "PresidentsDay": ["Dzień Prezydentów", "Presidents' Day"], "LentStart": ["Środa Popielcowa", "Ash Wednesday"],
    "LentWeek2": ["drugi tydzień Wielkiego Postu", "second week of Lent"], "StPatricksDay": ["Dzień św. Patryka", "St. Patrick's Day"],
    "Purim End": ["Purim", "Purim"], "OrthodoxEaster": ["Wielkanoc prawosławna", "Orthodox Easter"],
    "Pesach End": ["koniec Pesach", "end of Passover"], "Cinco De Mayo": ["Cinco de Mayo", "Cinco de Mayo"],
    "Mother's day": ["Dzień Matki", "Mother's Day"], "MemorialDay": ["Memorial Day", "Memorial Day"],
    "NBAFinalsStart": ["początek finałów NBA", "start of the NBA Finals"], "NBAFinalsEnd": ["koniec finałów NBA", "end of the NBA Finals"],
    "Father's day": ["Dzień Ojca", "Father's Day"], "IndependenceDay": ["Dzień Niepodległości USA", "Independence Day"],
    "Ramadan starts": ["początek ramadanu", "start of Ramadan"], "Eid al-Fitr": ["Id al-Fitr", "Eid al-Fitr"],
    "LaborDay": ["Labor Day", "Labor Day"], "ColumbusDay": ["Dzień Kolumba", "Columbus Day"],
    "Halloween": ["Halloween", "Halloween"], "EidAlAdha": ["Id al-Adha", "Eid al-Adha"],
    "VeteransDay": ["Dzień Weteranów", "Veterans Day"], "Thanksgiving": ["Święto Dziękczynienia", "Thanksgiving"],
    "Christmas": ["Boże Narodzenie", "Christmas"], "Chanukah End": ["koniec Chanuki", "end of Hanukkah"],
    "NewYear": ["Nowy Rok", "New Year's Day"], "OrthodoxChristmas": ["Boże Narodzenie prawosławne", "Orthodox Christmas"],
    "MartinLutherKingDay": ["Dzień Martina Luthera Kinga", "Martin Luther King Jr. Day"], "Easter": ["Wielkanoc", "Easter"],
  },
  // the same events in the genitive, for "the week before ..." in Polish (English needs no case)
  eventGen: {
    "Christmas": "Bożym Narodzeniem", "Thanksgiving": "Świętem Dziękczynienia", "Easter": "Wielkanocą",
    "SuperBowl": "Super Bowl", "IndependenceDay": "Dniem Niepodległości USA", "Halloween": "Halloween",
  },
  eventAfter: {
    "Christmas": "Bożym Narodzeniu", "Thanksgiving": "Święcie Dziękczynienia", "Easter": "Wielkanocy",
    "SuperBowl": "Super Bowl", "IndependenceDay": "Dniu Niepodległości USA", "Halloween": "Halloween",
  },
  pattern: [["gładki", "smooth"], ["nieregularny", "erratic"], ["sporadyczny", "intermittent"], ["skokowy", "lumpy"], ["brak sprzedaży", "no sales"]],
  patternSay: [
    ["sprzedaje się prawie co tydzień, w podobnych ilościach", "sells almost every week, in similar quantities"],
    ["sprzedaje się prawie co tydzień, ale ilości mocno się wahają", "sells almost every week, but the quantities swing"],
    ["ma tygodnie bez sprzedaży; gdy się sprzedaje, to w podobnych ilościach", "has weeks without sales; when it sells, the quantities are similar"],
    ["ma tygodnie bez sprzedaży, a ilości skaczą", "has weeks without sales, and the quantities jump"],
  ],
  patternDo: [
    ["Zamawiaj regularnie, co tydzień, według planu tygodniowego. To najbardziej przewidywalne produkty.",
     "Order regularly, every week, following the weekly plan. These are the most predictable products."],
    ["Zamawiaj co tydzień, ale trzymaj zapas na wahania. Pilnuj rocznej ilości z planu, a liczby tygodniowe traktuj jako średnią.",
     "Order every week but keep a buffer for the swings. Hold to the yearly quantity of the plan and read the weekly figures as an average."],
    ["Nie zamawiaj co tydzień. Zamawiaj rzadziej, małymi partiami, i pilnuj rocznej ilości z planu: w wielu tygodniach nic się nie sprzedaje.",
     "Do not order every week. Order less often, in small lots, and hold to the yearly quantity of the plan: in many weeks nothing sells."],
    ["Najtrudniejsze do przewidzenia. Trzymaj mały stały zapas i uzupełniaj go po sprzedaży; planu tygodniowego nie traktuj dosłownie.",
     "The hardest to predict. Keep a small fixed stock and refill it after a sale; do not take the weekly plan literally."],
  ],
  abc: [["kluczowe", "key"], ["ważne", "important"], ["pozostałe", "other"]],
  abcDo: [
    ["Klasa A daje większość przychodu: każdą zmianę zamówienia w tej grupie sprawdź osobno i przeglądaj ją najczęściej.",
     "Class A brings most of the revenue: check every change of an order in this group on its own, and review the group most often."],
    ["Klasa B: wystarczy okresowy przegląd listy.", "Class B: a periodic review of the list is enough."],
    ["Klasa C to mała część przychodu: stosuj proste zasady i przeglądaj ją najrzadziej.",
     "Class C is a small part of the revenue: use simple rules and review it least often."],
  ],
  months: {
    nom: ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"],
    gen: ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października", "listopada", "grudnia"],
    short: [["sty", "Jan"], ["lut", "Feb"], ["mar", "Mar"], ["kwi", "Apr"], ["maj", "May"], ["cze", "Jun"], ["lip", "Jul"], ["sie", "Aug"], ["wrz", "Sep"], ["paź", "Oct"], ["lis", "Nov"], ["gru", "Dec"]],
    long: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
  },
  group: {
    level: ["poziom i trend produktu", "level and trend of the product"], assortment: ["cena i asortyment", "price and assortment"],
    season: ["sezon (te same tygodnie w poprzednich latach)", "season (the same weeks in earlier years)"],
    climate: ["klimat (długość dnia, promieniowanie słoneczne)", "climate (day length, solar radiation)"],
    events: ["święta i wydarzenia", "holidays and events"], calendar: ["kalendarz (dni SNAP, dzień miesiąca)", "calendar (SNAP days, day of the month)"],
    macro: ["gospodarka (bezrobocie, inflacja, cena paliwa)", "economy (unemployment, inflation, fuel price)"],
  },
};
