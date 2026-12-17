Hours show initial offset in Hz, length shows preamble frames, offset shows Hz and limit shows Hz/s. Time is payload seconds. Errors include missing and excess bits. Offsets require sync and length only. Pairs require identical stdout. Other rows require sync, EOM, exact length and BER ≤ 1e-5.

|Test|WID|IL|Channel|dB|Seeds|s|Bits|Errors|BER|Early|Result|
|---|---|---|---|---|---|---|---|---|---|---|---|
|hour -39.17 fix|10|long|awgn|24|8004|3600|34560000|0|0|0|MEETS|
|hour -75 fix|10|long|awgn|24|8001|3600|34560000|0|0|0|MEETS|
|hour 46.33 fix|10|long|awgn|24|8006|3600|34560000|0|0|0|MEETS|
|hour 64.025 fix|10|long|awgn|24|8003|3600|34560000|0|0|0|MEETS|
|hour 7.19 fix|10|long|awgn|24|8005|3600|34560000|0|0|0|MEETS|
|hour 75 fix|10|long|awgn|24|8002|3600|34560000|0|0|0|MEETS|
|length 1 fix|10|long|awgn|24|8070–8072|540|5184000|0|0|0|MEETS|
|length 20 fix|10|long|awgn|24|8085–8087|540|5184000|0|0|0|MEETS|
|length 3 fix|10|long|awgn|24|8073–8075|540|5184000|0|0|0|MEETS|
|length 32 fix|10|long|awgn|24|8088–8090|540|5184000|0|0|0|MEETS|
|length 5 fix|10|long|awgn|24|8076–8078|540|5184000|0|0|0|MEETS|
|length 6 fix|10|long|awgn|24|8079–8081|540|5184000|0|0|0|MEETS|
|length 7 fix|10|long|awgn|24|8082–8084|540|5184000|0|0|0|MEETS|
|limit 10 fix|10|long|awgn|24|8110|3600|34560000|0|0|0|MEETS|
|limit 11 fix|10|long|awgn|24|8111|3600|34560000|0|0|0|MEETS|
|limit 12 fix|10|long|awgn|24|8112|3600|34560000|0|0|0|MEETS|
|limit 14 fix|10|long|awgn|24|8113|3600|34560000|0|0|0|MEETS|
|limit 16 fix|10|long|awgn|24|8114|3600|34560000|234|6.77083e-06|0|MEETS|
|limit 17 fix|10|long|awgn|24|8117|3600|34560000|1910|5.52662e-05|0|FAILS|
|limit 18 fix|10|long|awgn|24|8118|3600|34560000|34560000|1|1|FAILS|
|limit 20 fix|10|long|awgn|24|8120|3600|34560000|34560000|1|1|FAILS|
|limit 24 fix|10|long|awgn|24|8124|3600|34560000|34560000|1|1|FAILS|
|offset -75 fix|10|long|poor|30|8105–8108|1200|11520000|52|4.51389e-06|0|MEETS|
|offset 75 fix|10|long|poor|30|8101–8104|1200|11520000|55|4.77431e-06|0|MEETS|
|pair  fix|0|medium|awgn|-6|8401|600|45000|0|0|0|MEETS|
|pair  fix|0|medium|clean|None|8401|600|45000|0|0|0|MEETS|
|pair  fix|0|medium|poor|-1|8401|600|45000|0|0|0|MEETS|
|pair  fix|0|short|awgn|-6|8401|600|45000|0|0|0|MEETS|
|pair  fix|0|short|clean|None|8401|600|45000|0|0|0|MEETS|
|pair  fix|0|short|poor|-1|8401|600|45000|21065|0.468111|1|MEETS|
|pair  fix|1|medium|awgn|-3|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|medium|clean|None|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|medium|poor|3|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|short|awgn|-3|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|short|clean|None|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|short|poor|3|8401|600|90000|67|0.000744444|0|MEETS|
|pair  fix|1|ultra-short|awgn|-3|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|ultra-short|clean|None|8401|600|90000|0|0|0|MEETS|
|pair  fix|1|ultra-short|poor|3|8401|600|90000|766|0.00851111|0|MEETS|
|pair  fix|2|medium|awgn|0|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|medium|clean|None|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|medium|poor|5|8401|600|180000|167325|0.929583|1|MEETS|
|pair  fix|2|short|awgn|0|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|short|clean|None|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|short|poor|5|8401|600|180000|169375|0.940972|1|MEETS|
|pair  fix|2|ultra-short|awgn|0|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|ultra-short|clean|None|8401|600|180000|0|0|0|MEETS|
|pair  fix|2|ultra-short|poor|5|8401|600|180000|169387|0.941039|1|MEETS|
|pair  fix|3|medium|awgn|3|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|medium|clean|None|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|medium|poor|7|8401|600|360000|244288|0.678578|1|MEETS|
|pair  fix|3|short|awgn|3|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|short|clean|None|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|short|poor|7|8401|600|360000|303406|0.842794|1|MEETS|
|pair  fix|3|ultra-short|awgn|3|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|ultra-short|clean|None|8401|600|360000|0|0|0|MEETS|
|pair  fix|3|ultra-short|poor|7|8401|600|360000|276582|0.768283|1|MEETS|
|pair  fix|4|medium|awgn|5|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|medium|clean|None|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|medium|poor|10|8401|600|720000|224446|0.311731|1|MEETS|
|pair  fix|4|short|awgn|5|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|short|clean|None|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|short|poor|10|8401|600|720000|573770|0.796903|1|MEETS|
|pair  fix|4|ultra-short|awgn|5|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|ultra-short|clean|None|8401|600|720000|0|0|0|MEETS|
|pair  fix|4|ultra-short|poor|10|8401|600|720000|43182|0.059975|0|MEETS|
|pair  fix|5|medium|awgn|6|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|medium|clean|None|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|medium|poor|11|8401|600|960000|581849|0.606093|1|MEETS|
|pair  fix|5|short|awgn|6|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|short|clean|None|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|short|poor|11|8401|600|960000|573899|0.597811|1|MEETS|
|pair  fix|5|ultra-short|awgn|6|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|ultra-short|clean|None|8401|600|960000|0|0|0|MEETS|
|pair  fix|5|ultra-short|poor|11|8401|600|960000|339444|0.353587|0|MEETS|
|pair  fix|6|medium|awgn|9|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|medium|clean|None|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|medium|poor|14|8401|600|1920000|346694|0.18057|1|MEETS|
|pair  fix|6|short|awgn|9|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|short|clean|None|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|short|poor|14|8401|600|1920000|704032|0.366683|0|MEETS|
|pair  fix|6|ultra-short|awgn|9|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|ultra-short|clean|None|8401|600|1920000|0|0|0|MEETS|
|pair  fix|6|ultra-short|poor|14|8401|600|1920000|743163|0.387064|0|MEETS|
|pair  fix|7|medium|awgn|13|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|medium|clean|None|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|medium|poor|19|8401|600|2880000|945306|0.328231|0|MEETS|
|pair  fix|7|short|awgn|13|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|short|clean|None|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|short|poor|19|8401|600|2880000|1242708|0.431496|0|MEETS|
|pair  fix|7|ultra-short|awgn|13|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|ultra-short|clean|None|8401|600|2880000|0|0|0|MEETS|
|pair  fix|7|ultra-short|poor|19|8401|600|2880000|1267286|0.44003|0|MEETS|
|pair  fix|8|medium|awgn|16|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|medium|clean|None|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|medium|poor|23|8401|600|3840000|943536|0.245713|0|MEETS|
|pair  fix|8|short|awgn|16|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|short|clean|None|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|short|poor|23|8401|600|3840000|205918|0.0536245|0|MEETS|
|pair  fix|8|ultra-short|awgn|16|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|ultra-short|clean|None|8401|600|3840000|0|0|0|MEETS|
|pair  fix|8|ultra-short|poor|23|8401|600|3840000|726456|0.189181|0|MEETS|
|pair  fix|9|medium|awgn|19|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|medium|clean|None|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|medium|poor|27|8401|600|4800000|2103453|0.438219|0|MEETS|
|pair  fix|9|short|awgn|19|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|short|clean|None|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|short|poor|27|8401|600|4800000|723677|0.150766|0|MEETS|
|pair  fix|9|ultra-short|awgn|19|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|ultra-short|clean|None|8401|600|4800000|0|0|0|MEETS|
|pair  fix|9|ultra-short|poor|27|8401|600|4800000|1572636|0.327632|0|MEETS|
|pair  fix|10|medium|awgn|21|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|medium|clean|None|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|medium|poor|31|8401|600|5760000|11887|0.00206372|0|MEETS|
|pair  fix|10|short|awgn|21|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|short|clean|None|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|short|poor|31|8401|600|5760000|2455364|0.426278|0|MEETS|
|pair  fix|10|ultra-short|awgn|21|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|ultra-short|clean|None|8401|600|5760000|0|0|0|MEETS|
|pair  fix|10|ultra-short|poor|31|8401|600|5760000|1434282|0.249007|0|MEETS|
|pair  fix|11|medium|awgn|24|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|medium|clean|None|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|medium|poor|35|8401|600|7200000|2262942|0.314298|0|MEETS|
|pair  fix|11|short|awgn|24|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|short|clean|None|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|short|poor|35|8401|600|7200000|1516058|0.210564|0|MEETS|
|pair  fix|11|ultra-short|awgn|24|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|ultra-short|clean|None|8401|600|7200000|0|0|0|MEETS|
|pair  fix|11|ultra-short|poor|35|8401|600|7200000|3215811|0.44664|0|MEETS|
|pair  fix|12|medium|awgn|30|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|medium|clean|None|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|medium|poor|35|8401|600|9600000|3904558|0.406725|0|MEETS|
|pair  fix|12|short|awgn|30|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|short|clean|None|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|short|poor|35|8401|600|9600000|4108378|0.427956|0|MEETS|
|pair  fix|12|ultra-short|awgn|30|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|ultra-short|clean|None|8401|600|9600000|0|0|0|MEETS|
|pair  fix|12|ultra-short|poor|35|8401|600|9600000|4439400|0.462438|0|MEETS|
|pair  fix|13|medium|awgn|6|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|medium|clean|None|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|medium|poor|11|8401|600|1440000|731942|0.508293|0|MEETS|
|pair  fix|13|short|awgn|6|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|short|clean|None|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|short|poor|11|8401|600|1440000|382184|0.265406|0|MEETS|
|pair  fix|13|ultra-short|awgn|6|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|ultra-short|clean|None|8401|600|1440000|0|0|0|MEETS|
|pair  fix|13|ultra-short|poor|11|8401|600|1440000|488119|0.338972|0|MEETS|
|poor  fix|0|long|poor|-1|8201–8230|18000|1350000|0|0|0|MEETS|
|poor  base|0|long|poor|-1|8201–8230|18000|1350000|0|0|0|MEETS|
|poor  fix|1|long|poor|3|8201–8230|18000|2700000|0|0|0|MEETS|
|poor  base|1|long|poor|3|8201–8230|18000|2700000|0|0|0|MEETS|
|poor  fix|2|long|poor|5|8201–8230|18000|5400000|0|0|0|MEETS|
|poor  base|2|long|poor|5|8201–8230|18000|5400000|0|0|0|MEETS|
|poor  fix|3|long|poor|7|8201–8230|18000|10800000|0|0|0|MEETS|
|poor  base|3|long|poor|7|8201–8230|18000|10800000|0|0|0|MEETS|
|poor  fix|4|long|poor|10|8201–8230|18000|21600000|0|0|0|MEETS|
|poor  base|4|long|poor|10|8201–8230|18000|21600000|0|0|0|MEETS|
|poor  fix|5|long|poor|11|8201–8230|18000|28800000|0|0|0|MEETS|
|poor  base|5|long|poor|11|8201–8230|18000|28800000|0|0|0|MEETS|
|poor  fix|6|long|poor|14|8201–8230|18000|57600000|39|6.77083e-07|0|MEETS|
|poor  base|6|long|poor|14|8201–8230|18000|57600000|39|6.77083e-07|0|MEETS|
|poor  fix|7|long|poor|19|8201–8230|18000|86400000|32|3.7037e-07|0|MEETS|
|poor  base|7|long|poor|19|8201–8230|18000|86400000|32|3.7037e-07|0|MEETS|
|poor  fix|8|long|poor|23|8201–8230|18000|115200000|23|1.99653e-07|0|MEETS|
|poor  base|8|long|poor|23|8201–8230|18000|115200000|23|1.99653e-07|0|MEETS|
|poor  fix|9|long|poor|27|8201–8230|18000|144000000|60|4.16667e-07|0|MEETS|
|poor  base|9|long|poor|27|8201–8230|18000|144000000|60|4.16667e-07|0|MEETS|
|poor  fix|10|long|poor|31|8201–8230|18000|172800000|815|4.71644e-06|0|MEETS|
|poor  base|10|long|poor|31|8201–8230|18000|172800000|815|4.71644e-06|0|MEETS|
|poor  fix|13|long|poor|11|8201–8230|18000|43200000|26|6.01852e-07|0|MEETS|
|poor  base|13|long|poor|11|8201–8230|18000|43200000|26|6.01852e-07|0|MEETS|
|random  fix|10|long|awgn|24|8010–8069|10800|103680000|0|0|0|MEETS|
|white  fix|0|long|awgn|-6|8301–8306|3600|270000|0|0|0|MEETS|
|white  base|0|long|awgn|-6|8301–8306|3600|270000|0|0|0|MEETS|
|white  fix|1|long|awgn|-3|8301–8306|3600|540000|0|0|0|MEETS|
|white  base|1|long|awgn|-3|8301–8306|3600|540000|0|0|0|MEETS|
|white  fix|2|long|awgn|0|8301–8306|3600|1080000|0|0|0|MEETS|
|white  base|2|long|awgn|0|8301–8306|3600|1080000|0|0|0|MEETS|
|white  fix|3|long|awgn|3|8301–8306|3600|2160000|0|0|0|MEETS|
|white  base|3|long|awgn|3|8301–8306|3600|2160000|0|0|0|MEETS|
|white  fix|4|long|awgn|5|8301–8306|3600|4320000|0|0|0|MEETS|
|white  base|4|long|awgn|5|8301–8306|3600|4320000|0|0|0|MEETS|
|white  fix|5|long|awgn|6|8301–8306|3600|5760000|0|0|0|MEETS|
|white  base|5|long|awgn|6|8301–8306|3600|5760000|0|0|0|MEETS|
|white  fix|6|long|awgn|9|8301–8306|3600|11520000|0|0|0|MEETS|
|white  base|6|long|awgn|9|8301–8306|3600|11520000|0|0|0|MEETS|
|white  fix|7|long|awgn|13|8301–8306|3600|17280000|0|0|0|MEETS|
|white  base|7|long|awgn|13|8301–8306|3600|17280000|0|0|0|MEETS|
|white  fix|8|long|awgn|16|8301–8306|3600|23040000|0|0|0|MEETS|
|white  base|8|long|awgn|16|8301–8306|3600|23040000|0|0|0|MEETS|
|white  fix|9|long|awgn|19|8301–8306|3600|28800000|0|0|0|MEETS|
|white  base|9|long|awgn|19|8301–8306|3600|28800000|0|0|0|MEETS|
|white  fix|10|long|awgn|21|8301–8306|3600|34560000|0|0|0|MEETS|
|white  base|10|long|awgn|21|8301–8306|3600|34560000|0|0|0|MEETS|
|white  fix|11|long|awgn|24|8301–8306|3600|43200000|0|0|0|MEETS|
|white  base|11|long|awgn|24|8301–8306|3600|43200000|0|0|0|MEETS|
|white  fix|12|long|awgn|30|8301–8306|3600|57600000|0|0|0|MEETS|
|white  base|12|long|awgn|30|8301–8306|3600|57600000|0|0|0|MEETS|
|white  fix|13|long|awgn|6|8301–8306|3600|8640000|0|0|0|MEETS|
|white  base|13|long|awgn|6|8301–8306|3600|8640000|0|0|0|MEETS|

Paired stdout differences 0

Traffic uses expected padded bytes where EOM is omitted. Time includes gaps and silence. Errors penalize length differences. Early counts cases with any short record. MEETS requires retaining every passing case and individual message.

|WID|IL|Channel|dB|Seeds|s|Bits|Errors|BER|Early|Base passes|Final passes|Cases|Result|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|0|long|clean|None|8714,8716,8718,8720,8722,8724,8726,8728|1772.96|48944|0|0|0|32|32|32|MEETS|
|0|long|poor|-1|8715,8717,8719,8721,8723,8725,8727,8729|1772.96|48944|0|0|0|32|32|32|MEETS|
|0|long|sweep|24|15104,15107,15110,15113,15116,15119,15122,15125|1772.96|48944|0|0|0|28|32|32|MEETS|
|1|long|clean|None|8730,8732,8734,8736,8738,8740,8742,8744|1899.52|98672|0|0|0|32|32|32|MEETS|
|1|long|poor|3|8731,8733,8735,8737,8739,8741,8743,8745|1899.52|98672|6144|0.0622669|1|31|31|32|MEETS|
|1|long|sweep|24|15128,15131,15134,15137,15140,15143,15146,15149|1899.52|98672|0|0|0|27|32|32|MEETS|
|2|long|clean|None|8746,8748,8750,8752,8754,8756,8758,8760|1756.16|163184|0|0|0|32|32|32|MEETS|
|2|long|poor|5|8747,8749,8751,8753,8755,8757,8759,8761,9001,9002,9003,9004,9005,9006,9007,9008|3403.84|359792|0|0|0|64|64|64|MEETS|
|2|long|sweep|24|15152,15155,15158,15161,15164,15167,15170,15173|1756.16|163184|0|0|0|0|32|32|MEETS|
|3|long|clean|None|8762,8764,8766,8768,8770,8772,8774,8776|1492.96|213360|0|0|0|32|32|32|MEETS|
|3|long|poor|7|8763,8765,8767,8769,8771,8773,8775,8777|1492.96|213360|0|0|0|32|32|32|MEETS|
|3|long|sweep|24|15176,15179,15182,15185,15188,15191,15194,15197|1492.96|213360|0|0|0|0|32|32|MEETS|
|4|long|clean|None|8778,8780,8782,8784,8786,8788,8790,8792|1492.96|414064|0|0|0|32|32|32|MEETS|
|4|long|poor|10|8779,8781,8783,8785,8787,8789,8791,8793|1492.96|414064|0|0|0|32|32|32|MEETS|
|4|long|sweep|24|15200,15203,15206,15209,15212,15215,15218,15221|1492.96|414064|0|0|0|0|32|32|MEETS|
|5|long|clean|None|8794,8796,8798,8800,8802,8804,8806,8808|1558.667|614768|0|0|0|32|32|32|MEETS|
|5|long|poor|11|8795,8797,8799,8801,8803,8805,8807,8809|1558.667|614768|0|0|0|32|32|32|MEETS|
|5|long|sweep|24|15224,15227,15230,15233,15236,15239,15242,15245|1558.667|614768|0|0|0|0|32|32|MEETS|
|6|long|clean|None|8810,8812,8814,8816,8818,8820,8822,8824|1558.667|1216880|0|0|0|32|32|32|MEETS|
|6|long|poor|14|8811,8813,8815,8817,8819,8821,8823,8825|1558.667|1216880|0|0|0|32|32|32|MEETS|
|6|long|sweep|24|15248,15251,15254,15257,15260,15263,15266,15269|1558.667|1216880|0|0|0|0|32|32|MEETS|
|7|long|clean|None|8826,8828,8830,8832,8834,8836,8838,8840|1558.667|1818992|0|0|0|32|32|32|MEETS|
|7|long|poor|19|8827,8829,8831,8833,8835,8837,8839,8841|1558.667|1818992|0|0|0|32|32|32|MEETS|
|7|long|sweep|24|15272,15275,15278,15281,15284,15287,15290,15293|1558.667|1818992|0|0|0|0|32|32|MEETS|
|8|long|clean|None|8842,8844,8846,8848,8850,8852,8854,8856|1558.667|2421104|0|0|0|32|32|32|MEETS|
|8|long|poor|23|8843,8845,8847,8849,8851,8853,8855,8857|1558.667|2421104|0|0|0|32|32|32|MEETS|
|8|long|sweep|24|15296,15299,15302,15305,15308,15311,15314,15317|1558.667|2421104|0|0|0|0|32|32|MEETS|
|9|long|clean|None|8858,8860,8862,8864,8866,8868,8870,8872|1558.667|3023216|0|0|0|32|32|32|MEETS|
|9|long|poor|27|8859,8861,8863,8865,8867,8869,8871,8873|1558.667|3023216|0|0|0|32|32|32|MEETS|
|9|long|sweep|24|15320,15323,15326,15329,15332,15335,15338,15341|1558.667|3023216|0|0|0|0|32|32|MEETS|
|10|long|clean|None|8874,8876,8878,8880,8882,8884,8886,8888|1558.667|3625328|0|0|0|32|32|32|MEETS|
|10|long|poor|31|8600,8875,8877,8879,8881,8883,8885,8887,8889|2490.78|12265328|22|1.79367e-06|0|31|31|33|MEETS|
|10|long|sweep|24|15001,15344,15347,15350,15353,15356,15359,15362,15365|2490.78|12265328|0|0|0|0|33|33|MEETS|
|11|long|clean|None|8890,8892,8894,8896,8898,8900,8902,8904|1755.6|6033776|0|0|0|32|32|32|MEETS|
|11|long|poor|35|8891,8893,8895,8897,8899,8901,8903,8905|1755.6|6033776|66766|0.0110654|0|8|8|32|MEETS|
|11|long|sweep|24|15368,15371,15374,15377,15380,15383,15386,15389|1755.6|6033776|0|0|0|0|32|32|MEETS|
|12|long|clean|None|8906,8908,8910,8912,8914,8916,8918,8920|1755.6|8040816|0|0|0|32|32|32|MEETS|
|12|long|poor|35|8907,8909,8911,8913,8915,8917,8919,8921|1755.6|8040816|7050018|0.876779|0|0|0|32|MEETS|
|12|long|sweep|24|15392,15395,15398,15401,15404,15407,15410,15413|1755.6|8040816|4846882|0.602785|0|0|0|32|MEETS|
|13|long|clean|None|8922,8924,8926,8928,8930,8932,8934,8936|1558.667|915824|0|0|0|32|32|32|MEETS|
|13|long|poor|11|8923,8925,8927,8929,8931,8933,8935,8937|1558.667|915824|0|0|0|32|32|32|MEETS|
|13|long|sweep|24|15416,15419,15422,15425,15428,15431,15434,15437|1558.667|915824|0|0|0|0|32|32|MEETS|
