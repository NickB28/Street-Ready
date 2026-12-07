# Data sources (Week 09)

Both files were downloaded by hand from data.gov.sg on 2026-12-07.

## 1. Resale flat prices, Jan 2017 onwards

- URL: https://data.gov.sg/datasets/d_8b84c4ee58e3cfc0ece0d773c8ca6abc/view
- Local file: `week-09/data/resale_2017_onwards.csv` (NOT committed, 23 MB, listed in .gitignore)
- Data rows: 246395
- SHA-256: E8DC0A654CE75E9274D993D0B997E4F2C20EA00252D50961DF9F19B51107EFF7

## 2. HDB Property Information

- URL: https://data.gov.sg/datasets/d_17f5382f26140b1fdae0ba2ef6239d2f/view
- Local file: `week-09/data/property_information.csv`
- Data rows: 13392
- SHA-256: D528EA2D6FC3F57AB4C8199ED15EA5EAAC0109FE659E09EF91910DFE417AF2EB
- Page said "last updated 08 Oct 2026", updated quarterly.

## Sample

`week-09/data/resale_sample.csv` has 2004 rows: the header plus every 123rd data row of the full file, so it covers all years. It is committed so the tests and loader can run without the big download.
