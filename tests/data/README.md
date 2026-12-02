# Test data

`calendar.csv` is the original calendar file of the M5 forecasting competition
(Walmart), unchanged: one row per day from 2011-01-29 to 2016-06-19 with the
Walmart week, up to two events and the SNAP flags of three states.

Source: M5 Forecasting - Accuracy data, Zenodo record 12636070
(https://zenodo.org/records/12636070), licence CC BY 4.0.

It is the only real file the tests carry (103 kB). The tests use it to check
that the event rules in `magazyn.events` reproduce the real calendar, and the
synthetic sales fixture borrows its dates, weeks, events and SNAP flags. The
sales and price files are never part of the repository.
