# Executive summary - penguins.csv

**Penguin body mass, sex balance, and island flipper length insights**

1. Gentoo penguins have the highest average body mass (**5076**) - Heavier species may need more space and food.
2. Gentoo sex distribution is slightly male-biased (**0.513**) - Males are a touch more common than females.
3. Biscoe island has the highest average flipper length (**209.7**) - Flipper length here exceeds the overall average of 200.9.

**How I got these numbers**
- What is the average body mass for each species, and which species has the highest average? -> `SELECT species, COUNT(*) AS n, AVG(body_mass_g) AS avg_body_mass FROM data GROUP BY species ORDER BY avg_body_mass DESC LIMIT 50;`
- What proportion of male and female penguins exists within each species? -> `SELECT species, sex, COUNT(*) AS n, COUNT(*) * 1.0 / SUM(COUNT(*)) OVER (PARTITION BY species) AS proportion FROM data WHERE sex IN ('MALE','FEMALE') GROUP BY species, sex ORDER BY species, sex`
- Which island has the highest average flipper length, and how does that average compare to the overall average flipper length? -> `WITH island_avg AS (SELECT island, AVG(flipper_length_mm) AS avg_flipper, COUNT(*) AS n FROM data GROUP BY island), overall AS (SELECT AVG(flipper_length_mm) AS overall_avg FROM data) SELECT i.island, i.avg_flipper, i.n, o.overall_avg FROM island_avg i CROSS JOIN overall o ORDER BY i.avg_flipper DESC LIMIT 1;`

_Grounded: True | LLM calls: 8 | est. cost: $0.0015 | trace: traces/20261211-034430-e16712.json_

---

# Executive summary - tips.csv

**Key tipping and spending insights for the week**

1. Male customers tip on average $3.09, slightly higher than female customers' $2.83. (**3.09**) - Men tend to tip more.
2. Smokers tip about 16.32% of their bill, non-smokers 15.93%. (**16.32**) - Smokers leave a marginally higher tip ratio.
3. Friday has the highest average bill per customer at $8.15, compared to Saturday $8.12, Sunday $7.53, Thursday $7.21. (**8.15**) - Friday attracts slightly higher spending.

**Caveats**
- Friday sample size is only 19, so results may be less reliable.

**How I got these numbers**
- What is the average tip amount for male vs female customers? -> `SELECT sex, AVG(tip) AS avg_tip, COUNT(*) AS n FROM data GROUP BY sex`
- How does the tip-to-total_bill ratio differ between smokers and non-smokers? -> `SELECT smoker AS smoker_status, AVG(tip/total_bill) AS avg_ratio, COUNT(*) AS n FROM data GROUP BY smoker`
- Which day of the week has the highest average total bill per customer? -> `WITH per_day AS (SELECT day, SUM(total_bill) AS total_bill_sum, SUM(size) AS total_customers, COUNT(*) AS n FROM data GROUP BY day) SELECT day, total_bill_sum / total_customers AS avg_total_bill_per_customer, n FROM per_day ORDER BY avg_total_bill_per_customer DESC LIMIT 50;`

_Grounded: True | LLM calls: 6 | est. cost: $0.0012 | trace: traces/20261211-034532-c0d612.json_

---

# Executive summary - titanic.csv

**Titanic Survival Insights**

1. First class passengers had the highest survival rate. (**0.63**) - First class passengers had the highest survival rate.
2. Females were far more likely to survive than males. (**0.74**) - Females were far more likely to survive than males.
3. Survivors paid almost double the fare of those who didn't. (**48.40**) - Survivors paid almost double the fare of those who didn't.

**How I got these numbers**
- What is the survival rate for passengers in each passenger class (1st, 2nd, 3rd)? -> `SELECT pclass AS class, AVG(survived) AS survival_rate, COUNT(*) AS n FROM data GROUP BY pclass ORDER BY pclass`
- How does the survival rate differ between male and female passengers? -> `SELECT sex AS gender, COUNT(*) AS n, AVG(survived) AS survival_rate FROM data GROUP BY sex`
- What is the average fare paid by passengers who survived compared to those who did not survive? -> `SELECT survived, COUNT(*) AS n, AVG(fare) AS avg_fare FROM data GROUP BY survived ORDER BY survived`

_Grounded: True | LLM calls: 5 | est. cost: $0.0007 | trace: traces/20261211-034611-ee6fa7.json_