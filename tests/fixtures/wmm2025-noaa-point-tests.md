# Official NOAA/NCEI WMM2025 point test values

Source: NOAA/NCEI, "Test Values for WMM2025", published PDF linked from
https://www.ncei.noaa.gov/products/world-magnetic-model
Retrieved 2026-12-08. Heights are WGS84 ellipsoid heights.
Values are copied at the precision published by NOAA.

Columns: decimalYear, heightKm, latitudeDeg, longitudeDeg,
X_nT, Y_nT, Z_nT, H_nT, F_nT, inclinationDeg, declinationDeg.

| decimalYear | heightKm | lat | lon | X | Y | Z | H | F | I | D |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2025.0 | 0 | 80 | 0 | 6521.6 | 145.9 | 54791.5 | 6523.2 | 55178.5 | 83.21 | 1.28 |
| 2025.0 | 0 | 0 | 120 | 39677.8 | -109.6 | -10580.2 | 39677.9 | 41064.3 | -14.93 | -0.16 |
| 2025.0 | 0 | -80 | 240 | 6117.5 | 15751.9 | -52022.5 | 16898.1 | 54698.2 | -72.00 | 68.78 |
| 2025.0 | 100 | 80 | 0 | 6216.0 | 92.4 | 52598.8 | 6216.7 | 52964.9 | 83.26 | 0.85 |
| 2025.0 | 100 | 0 | 120 | 37688.6 | -96.2 | -10152.1 | 37688.7 | 39032.1 | -15.08 | -0.15 |
| 2025.0 | 100 | -80 | 240 | 5907.6 | 14780.3 | -49540.7 | 15917.1 | 52035.0 | -72.19 | 68.21 |
| 2027.5 | 0 | 80 | 0 | 6500.8 | 294.5 | 54869.4 | 6507.5 | 55253.9 | 83.24 | 2.59 |
| 2027.5 | 0 | 0 | 120 | 39701.6 | -167.4 | -10381.8 | 39702.0 | 41036.9 | -14.65 | -0.24 |
| 2027.5 | 0 | -80 | 240 | 6200.7 | 15730.3 | -51783.7 | 16908.3 | 54474.2 | -71.92 | 68.49 |
| 2027.5 | 100 | 80 | 0 | 6196.7 | 233.8 | 52670.5 | 6201.1 | 53034.3 | 83.29 | 2.16 |
| 2027.5 | 100 | 0 | 120 | 37711.5 | -148.7 | -9969.8 | 37711.8 | 39007.4 | -14.81 | -0.23 |
| 2027.5 | 100 | -80 | 240 | 5984.0 | 14760.1 | -49317.7 | 15927.0 | 51825.7 | -72.10 | 67.93 |

The official PDF also publishes annual variation (SV) values; the initial
point fixture intentionally focuses on the principal field outputs. SV
fixtures can be added with separate assertions during the numerical engine
implementation.
