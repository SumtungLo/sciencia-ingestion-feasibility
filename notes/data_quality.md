# Data quality profile (auto-generated)

Raw runs: ['run_20261117T144810Z.json', 'run_20261117T145007Z.json']

## Run 1: 22,893 rows, 15 apps

### Per app

| app_id                            |    n |   uniq | oldest     | newest           |   mean_score |   reply_rate |   median_len |   span_days |
|:----------------------------------|-----:|-------:|:-----------|:-----------------|-------------:|-------------:|-------------:|------------:|
| com.amazon.mShop.android.shopping | 1600 |   1600 | 2026-11-04 | 2026-11-16 14:43 |         2.65 |         0    |         87.5 |       12.51 |
| com.duolingo                      | 1600 |   1600 | 2026-11-14 | 2026-11-16 14:47 |         4.46 |         0    |         30   |        1.69 |
| com.fitbit.FitbitMobile           | 1600 |   1600 | 2026-10-14 | 2026-11-16 14:30 |         2.03 |         0.52 |        136   |       33.53 |
| com.google.android.apps.maps      | 1600 |   1600 | 2026-11-09 | 2026-11-16 14:28 |         3.54 |         0.13 |         19   |        6.86 |
| com.instagram.android             | 1600 |   1600 | 2026-11-16 | 2026-11-16 14:48 |         3.65 |         0    |         18   |        0.47 |
| com.king.candycrushsaga           | 1600 |   1600 | 2026-11-04 | 2026-11-16 14:21 |         4.45 |         0    |         14   |       12.09 |
| com.netflix.mediaclient           | 1600 |   1600 | 2026-11-10 | 2026-11-16 14:44 |         4.26 |         0    |         26   |        5.9  |
| com.paypal.android.p2pmobile      | 1600 |   1600 | 2026-10-21 | 2026-11-16 14:46 |         2.61 |         0.01 |         68   |       26.33 |
| com.robinhood.android             | 1600 |   1600 | 2026-09-25 | 2026-11-16 14:20 |         4.23 |         0.81 |         43   |       52.3  |
| com.simplemobiletools.calculator  |  493 |    493 | 2016-08-01 | 2026-11-05 16:21 |         3.67 |         0.36 |         46   |     3748.51 |
| com.spotify.music                 | 1600 |   1600 | 2026-11-12 | 2026-11-16 14:43 |         3.73 |         0.14 |         35.5 |        3.66 |
| com.ubercab                       | 1600 |   1600 | 2026-11-12 | 2026-11-16 14:44 |         3.9  |         0    |         18   |        4.02 |
| com.whatsapp                      | 1600 |   1600 | 2026-11-16 | 2026-11-16 14:48 |         4.21 |         0    |         11   |        0.49 |
| com.zhiliaoapp.musically          | 1600 |   1600 | 2026-11-14 | 2026-11-16 14:49 |         3.85 |         0.84 |         19   |        1.98 |
| org.mozilla.firefox               | 1600 |   1600 | 2026-11-02 | 2026-11-16 14:47 |         4.55 |         0.96 |         39   |       13.84 |

### Missing rate per field

|                      | missing   |
|:---------------------|:----------|
| reviewId             | 0.0%      |
| userName             | 0.0%      |
| userImage            | 0.0%      |
| content              | 0.0%      |
| score                | 0.0%      |
| thumbsUpCount        | 0.0%      |
| reviewCreatedVersion | 17.4%     |
| at                   | 0.0%      |
| replyContent         | 75.3%     |
| repliedAt            | 75.3%     |
| appVersion           | 17.4%     |
| app_id               | 0.0%      |
| category             | 0.0%      |
| fetched_at           | 0.0%      |
| len                  | 0.0%      |
| at_dt                | 0.0%      |

### Duplicates

- duplicate reviewId within run: 0
- repeated (app, content) texts: 3017 (13.2%)

### Text quality

- empty/whitespace content: 0
- length <=3 chars: 596 (2.6%)
- length <=10 chars: 25.2%
- non-Latin script: 3.0%
- appVersion != reviewCreatedVersion: 3991
- score outside 1..5: 0
- future timestamps: 0

### Score distribution

|   score | share   |
|--------:|:--------|
|       1 | 24.0%   |
|       2 | 4.8%    |
|       3 | 5.0%    |
|       4 | 7.6%    |
|       5 | 58.6%   |

### Most repeated texts

| content   |   count |
|:----------|--------:|
| good      |     990 |
| nice      |     352 |
| very good |     162 |
| excellent |     142 |
| great     |     134 |
| best      |     109 |
| good app  |     107 |
| ok        |     104 |

## Repeat collection (run_20261117T144810Z.json vs run_20261117T145007Z.json)

- run1 rows 22,893, run2 rows 21,493, overlap 21,478
- content changed: 0
- score changed: 0
- thumbsUpCount changed: 1
- reply added: 0, reply text changed: 0
- new in run2 only: 15; dropped from run2: 1,415

| app_id                            |   run1 |   run2 |   overlap |
|:----------------------------------|-------:|-------:|----------:|
| com.amazon.mShop.android.shopping |   1600 |   1500 |      1500 |
| com.duolingo                      |   1600 |   1500 |      1500 |
| com.fitbit.FitbitMobile           |   1600 |   1500 |      1500 |
| com.google.android.apps.maps      |   1600 |   1500 |      1498 |
| com.instagram.android             |   1600 |   1500 |      1493 |
| com.king.candycrushsaga           |   1600 |   1500 |      1500 |
| com.netflix.mediaclient           |   1600 |   1500 |      1500 |
| com.paypal.android.p2pmobile      |   1600 |   1500 |      1500 |
| com.robinhood.android             |   1600 |   1500 |      1500 |
| com.simplemobiletools.calculator  |    493 |    493 |       493 |
| com.spotify.music                 |   1600 |   1500 |      1500 |
| com.ubercab                       |   1600 |   1500 |      1500 |
| com.whatsapp                      |   1600 |   1500 |      1494 |
| com.zhiliaoapp.musically          |   1600 |   1500 |      1500 |
| org.mozilla.firefox               |   1600 |   1500 |      1500 |
