# Umbanda calendar

The optional built-in Umbanda calendar repeats the documented Gregorian month/day
every year within Chronos’s supported year domain (1–9999). This is a recurrence
rule, not a claim of historical observance throughout that period. Dates remain
religious observances; they do not mark non-working public holidays.

FUCESP supplies the Orixá dates below; TUCTVC supplies the approved Oxalá date.
Regional and alternative dates remain separate. This selection does not claim
agreement across Umbanda communities. Sources reviewed on 14 November 2026.

| Observance | Annual date | Reference |
| --- | --- | --- |
| Oxóssi | 20/01 | [FUCESP](https://www.fucesp.com.br/oxossi), [FUCESP](https://www.fucesp.com.br/post/oxossi) |
| Iemanjá | 02/02 | [FUCESP](https://www.fucesp.com.br/post/dia-de-yemanja-02-02) |
| Ogum — São Paulo | 23/04 | [FUCESP](https://www.fucesp.com.br/ogum), [FUCESP](https://www.fucesp.com.br/post/dia-de-ogum-oficial) |
| Exu | 13/06 | [FUCESP](https://www.fucesp.com.br/post/santo-ant%C3%B4nio-sincretizado-com-ex%C3%BA-%C3%A9-o-primeiro-orix%C3%A1-homenageado-em-junho) |
| Ogum — Bahia | 13/06 | [FUCESP](https://www.fucesp.com.br/ogum) |
| Xangô | 24/06 | [FUCESP](https://www.fucesp.com.br/xango) |
| Xangô | 29/06 | [FUCESP](https://www.fucesp.com.br/xango) |
| Nanã | 26/07 | [FUCESP](https://www.fucesp.com.br/nana) |
| Obaluaê | 16/08 | [FUCESP](https://www.fucesp.com.br/obaluae) |
| Ibeji / Erês | 27/09 | [FUCESP](https://www.fucesp.com.br/eres-ibejadas) |
| Xangô | 30/09 | [FUCESP](https://www.fucesp.com.br/xango) |
| Ossain | 05/10 | [FUCESP](https://www.fucesp.com.br/ossain) |
| Oxum | 12/10 | [FUCESP](https://www.fucesp.com.br/oxum) |
| Obaluaê | 02/11 | [FUCESP](https://www.fucesp.com.br/obaluae) |
| Iansã | 04/12 | [FUCESP](https://www.fucesp.com.br/iansa) |
| Oxum | 08/12 | [FUCESP](https://www.fucesp.com.br/oxum) |
| Obaluaê | 17/12 | [FUCESP](https://www.fucesp.com.br/obaluae) |
| Oxalá | 25/12 | [TUCTVC](https://tuctvc.com/AUmbanda_OXALA.php) |

No annual date was established from the reviewed FUCESP sources for
[Obá](https://www.fucesp.com.br/oba),
[Oxumaré](https://www.fucesp.com.br/oxumare), or
[Logunedé](https://www.fucesp.com.br/logun). They have no generated event.
Institutional meetings, ceremonies and tentative dates are excluded.

Implementation: `files/chronos@geraldo-netto/religiousHolidays.js`.
Permanent recurrence, overlap and invalid-year checks: `test/umbanda.test.js`.
Enabling the calendar makes no network request. Source links appear in About.
