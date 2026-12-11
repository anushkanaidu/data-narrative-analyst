# Executive summary - penguins.csv

**Gentoo Penguins Lead in Weight and Flipper Length**

1. Gentoo penguins weigh the most, averaging 5076g, highest among species. (**5076**) - They are the heaviest penguins.
2. Gentoo population is slightly male-dominant, 51% male. (**51**) - Males slightly outnumber females.
3. Biscoe island has longest flippers, 209.7mm, above overall 200.9mm. (**209.7**) - Flippers are longer here.

**How I got these numbers**
- What is the average body mass for each species, and which species has the highest average? -> `SELECT species, COUNT(*) AS n, AVG(body_mass_g) AS avg_body_mass FROM data GROUP BY species ORDER BY avg_body_mass DESC LIMIT 50;`
- What proportion of male and female penguins exists within each species? -> `SELECT species, sex, COUNT(*) AS n, COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (PARTITION BY species) AS proportion FROM data WHERE sex IN ('MALE','FEMALE') GROUP BY species, sex ORDER BY species, sex`
- Which island has the highest average flipper length, and how does that average compare to the overall average flipper length? -> `WITH island_avg AS (SELECT island, AVG(flipper_length_mm) AS avg_flipper, COUNT(*) AS n FROM data GROUP BY island), overall AS (SELECT AVG(flipper_length_mm) AS overall_avg FROM data) SELECT i.island, i.avg_flipper AS avg_flipper_length, i.n, o.overall_avg FROM island_avg i CROSS JOIN overall o ORDER BY i.avg_flipper DESC LIMIT 1;`

_Grounded: True | LLM calls: 8 | est. cost: $0.0019 | trace: traces/20261211-025644-716241.json_

---

# Executive summary - tips.csv

**Key insights on tipping and dining patterns**

1. Male customers tip on average $3.09, female $2.83 (**3.09**) - Men tip more, indicating gender influence.
2. Smokers leave a tip ratio of 0.163 versus 0.159 for non-smokers (**0.163**) - Smokers tip slightly higher proportionally.
3. Friday has the highest average bill of $8.15 per customer (**8.15**) - Friday attracts higher spending customers.

**Caveats**
- Friday sample size is small (19), results may not generalize.

**How I got these numbers**
- What is the average tip amount for male vs female customers? -> `SELECT sex, AVG(tip) AS avg_tip, COUNT(*) AS n FROM data GROUP BY sex`
- How does the tip-to-total_bill ratio differ between smokers and non-smokers? -> `SELECT smoker AS smoker_status, AVG(tip/total_bill) AS avg_ratio, COUNT(*) AS n FROM data GROUP BY smoker`
- Which day of the week has the highest average total bill per customer? -> `WITH per_day AS (SELECT day, SUM(total_bill) AS total_bill_sum, SUM(size) AS total_customers, COUNT(*) AS n FROM data GROUP BY day) SELECT day, total_bill_sum / total_customers AS avg_total_bill_per_customer, n FROM per_day ORDER BY avg_total_bill_per_customer DESC LIMIT 50;`

_Grounded: True | LLM calls: 6 | est. cost: $0.0012 | trace: traces/20261211-025753-ff3b05.json_

---

# Executive summary - titanic.csv

**Titanic Survival Insights**

1. First‑class passengers had a 63% survival rate. (**0.63**) - Class mattered; higher class had better odds.
2. Females survived 74% of the time, compared to 19% for males. (**0.74**) - Gender strongly influenced survival.
3. Survivors paid an average fare of $48, versus $22 for those who didn't. (**48.40**) - Higher fare correlated with survival.

**How I got these numbers**
- What is the survival rate for passengers in each passenger class (1st, 2nd, 3rd)? -> `SELECT pclass AS class, AVG(survived) AS survival_rate, COUNT(*) AS n FROM data GROUP BY pclass ORDER BY pclass`
- How does the survival rate differ between male and female passengers? -> `SELECT sex AS gender, COUNT(*) AS n, AVG(survived) AS survival_rate FROM data GROUP BY sex`
- What is the average fare paid by passengers who survived compared to those who did not survive? -> `SELECT survived, COUNT(*) AS n, AVG(fare) AS avg_fare FROM data GROUP BY survived ORDER BY survived`

_Grounded: True | LLM calls: 5 | est. cost: $0.0008 | trace: traces/20261211-025842-0d9622.json_