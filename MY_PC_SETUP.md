# تشغيل المشروع على جهازي

الدليل ده مكتوب مخصوص لجهازي. الدليل العام لأي جهاز جديد في [SETUP.md](SETUP.md).

## اللي موجود على الجهاز ده

| الحاجة | الحالة |
|---|---|
| Git 2.51 / Python 3.13 / Docker Desktop | متسطّبين ✅ |
| Arduino IDE | متسطّب من Microsoft Store، **نسخة 1.8.57** (النسخة القديمة الكلاسيك). الخطوات تحت مكتوبة على النسخة دي |
| Mosquitto | فيه Mosquitto متسطّب كـ Windows service وماسك port **1883**، فالمشروع بيستخدم **1884** للـ broker بتاع Docker |
| Grafana | port 3000 مستخدم، فالمشروع بيستخدم **3001** |
| المساحة | حوالي 10 GB فاضيين على C:. الـ ESP32 board package بياخد حوالي 2 GB |

---

## الجزء 1: تجهيز المشروع (مرة واحدة بس)

### 1. نزّلي الـ repo في فولدر ثابت

```powershell
cd $HOME\Documents
git clone https://github.com/tayf2627/Solar_PV_Panel_Performance_Digital_Twin.git
cd Solar_PV_Panel_Performance_Digital_Twin
git checkout feat/csv-mqtt-layer
```

السطر الأخير ضروري طول ما الـ PR لسه ما اتعملهوش merge.

### 2. الـ Python environment

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
```

لازم كل الـ tests تعدّي. لو الـ PowerShell رفض يشغّل `activate`، شغّلي الأمر ده مرة واحدة وبعدين جرّبي تاني:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 3. ملف الإعدادات `.env`

اعملي ملف اسمه `.env` في فولدر المشروع (جنب `docker-compose.yml`) وفيه السطور دي، وغيّري الباسوردات:

```
INFLUX_USER=admin
INFLUX_PASSWORD=اكتبي-باسورد-هنا
INFLUX_TOKEN=اكتبي-توكن-طويل-عشوائي-هنا
GRAFANA_USER=admin
GRAFANA_PASSWORD=اكتبي-باسورد-هنا
GRAFANA_PORT=3001
MQTT_PORT=1884
```

الملف ده مش بيترفع على GitHub.

### 4. خلّي سكريبتات Python تستخدم port 1884 دايماً

```powershell
setx PV_MQTT_PORT 1884
```

اقفلي الـ terminal وافتحي واحد جديد عشان الإعداد يشتغل. من غيره السكريبتات هتكلّم الـ Mosquitto القديم اللي على 1883، والداشبورد هيفضل فاضي.

---

## الجزء 2: تشغيل الداشبورد بداتا تجريبية (من غير hardware)

1. افتحي **Docker Desktop** واستني لحد ما يكتب *Engine running*.
2. في فولدر المشروع:

   ```powershell
   docker compose up -d
   ```

3. **Terminal 1**: الـ twin (سيبيه شغال):

   ```powershell
   .venv\Scripts\activate
   python -m solar_pv_digital_twin.mqtt_twin
   ```

   استني لحد ما يكتب `subscribing`.

4. **Terminal 2**: شغّلي يوم متسجّل:

   ```powershell
   .venv\Scripts\activate
   python -m solar_pv_digital_twin.mqtt_publisher --csv data/shading_day.csv --today --speed 300
   ```

5. افتحي **http://localhost:3001** ← Dashboards ← PV Digital Twin ← *Solar PV Digital Twin*.

---

## الجزء 3: Arduino IDE لأول مرة

### 1. ضيفي الـ ESP32 للـ Arduino IDE

1. افتحي **Arduino IDE** من الـ Start menu.
2. **File ← Preferences**. في خانة **Additional Boards Manager URLs** حطي اللينك ده، وبعدين **OK**:

   ```
   https://espressif.github.io/arduino-esp32/package_esp32_index.json
   ```

3. **Tools ← Board ← Boards Manager...**. اكتبي `esp32` في البحث، واختاري **esp32 by Espressif Systems**، ودوسي **Install**. هياخد وقت لأنه حوالي 2 GB.

### 2. سطّبي المكتبات

**Sketch ← Include Library ← Manage Libraries...**. ابحثي عن كل مكتبة ودوسي **Install**:

| ابحثي عن | المكتبة الصح |
|---|---|
| `OneWire` | OneWire by **Paul Stoffregen** |
| `DallasTemperature` | DallasTemperature by **Miles Burton** (لو سألك على dependencies اختاري **Install all**) |
| `PubSubClient` | PubSubClient by **Nick O'Leary** |

### 3. وصّلي الـ ESP32 بالجهاز

1. وصّليه بكابل USB **بينقل داتا**. كابلات كتير بتشحن بس، ودي مش هتظهر خالص.
2. افتحي **Device Manager** (كليك يمين على Start). تحت **Ports (COM & LPT)** لازم يظهر **Silicon Labs CP210x USB to UART Bridge (COM?)**. افتكري رقم الـ COM.
3. لو ما ظهرش، سطّبي الـ driver من موقع Silicon Labs: **CP210x Universal Windows Driver**:
   https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers
   وبعدين شيلي الكابل ورجّعيه تاني.

### 4. جهّزي ملف `secrets.h`

1. اعرفي الـ IP بتاع جهازك:

   ```powershell
   ipconfig
   ```

   خدي الـ **IPv4 Address** اللي تحت *Wireless LAN adapter Wi-Fi*، زي `192.168.1.20`.

2. في فولدر المشروع:

   ```powershell
   copy firmware\esp32_pv_node\secrets.example.h firmware\esp32_pv_node\secrets.h
   ```

3. هتعدّلي الملف ده من جوه الـ Arduino IDE في الخطوة الجاية.

ملاحظات:
- الـ ESP32 بيشتغل على Wi-Fi **2.4 GHz** بس، مش 5 GHz.
- الـ ESP32 والجهاز لازم يكونوا على **نفس الشبكة**.
- الشبكة لازم يكون فيها إنترنت، عشان الـ ESP32 بياخد الساعة من النت.
- الـ IP بتاع الجهاز ممكن يتغير لو عملتي restart للراوتر. لو الـ ESP32 بطّل يتصل، اعملي `ipconfig` تاني وعدّلي `MQTT_HOST`.

### 5. افتحي الكود وعدّلي الإعدادات

1. **File ← Open...** ← `firmware\esp32_pv_node\esp32_pv_node.ino`.
2. هتلاقي فوق tabs: `esp32_pv_node`، `config.h`، `secrets.h`، `secrets.example.h`.
3. افتحي tab **secrets.h** وعدّلي السطور دي:

   ```cpp
   #define WIFI_SSID       "اسم-الواي-فاي"
   #define WIFI_PASSWORD   "باسورد-الواي-فاي"
   #define MQTT_HOST       "192.168.1.20"   // الـ IPv4 من ipconfig
   #define MQTT_PORT       1884             // مهم: 1884 على الجهاز ده
   ```

4. **File ← Save** أو `Ctrl+S`.

### 6. اختاري الـ board والـ port

- **Tools ← Board ← ESP32 Arduino ← ESP32 Dev Module**
- **Tools ← Port ← COM?** (نفس الرقم اللي ظهر في Device Manager)

### 7. Compile وبعدين Upload

1. دوسي **✓ Verify** (أول زرار فوق على الشمال). أول مرة بتاخد وقت. لازم في الآخر يكتب **Done compiling**. لو ظهر error باللون البرتقالي، انسخيه وابعتيه.
2. دوسي **→ Upload**. لو وقف عند `Connecting.....`، دوسي على زرار **BOOT** اللي على البورد وفضلي دايسة لحد ما تبدأ نسبة مئوية تظهر، وبعدين سيبيه.
3. لازم في الآخر يكتب **Done uploading** / `Hard resetting via RTS pin...`.
4. لو الـ upload فشل كذا مرة: **Tools ← Upload Speed ← 115200** وجرّبي تاني.

### 8. اتفرّجي على الـ Serial Monitor

1. **Tools ← Serial Monitor** (أو `Ctrl+Shift+M`).
2. تحت على اليمين اختاري **115200 baud**.
3. دوسي زرار **EN** على البورد عشان يبدأ من الأول. المفروض تشوفي حاجة زي كده:

   ```
   === SOLAR PV DIGITAL TWIN - ESP32 NODE ===
   [cal] measuring ACS712 zero, make sure no current flows...
   [cal] zero = 1250.3 mV (saved)
   [wifi] connecting to MyWiFi.....
   [wifi] connected, IP 192.168.1.37, RSSI -55 dBm
   [mqtt] connecting to 192.168.1.20:1884 ... ok
   [data] V=17.85 V  I=1.021 A  P=18.23 W  light=2410 mV  T=41.25 C
   [mqtt] sent {"ts":"...","v":17.850,...}
   ```

   وكل ثانيتين هيظهر جدول القرايات نفسه بتاع كود اختبار الهاردوير (`SOLAR PV READINGS`). فيه الـ raw ADC والجهد والتيار والقدرة وحالة الـ Wi-Fi والـ MQTT، واستخدميه في المعايرة بالمالتيميتر. لو عاوزة تقفليه، خلي `READINGS_PRINT_MS` بـ `0` في `config.h`.

**مهم:** أول تشغيل بيعمل calibration للـ current sensor، فلازم اللوحة تكون **مفصولة أو متغطية خالص** وقتها. الرقم بيتحفظ على البورد. لو عاوزة تعيديه بعد كده: دوسي **EN**، وبعدين دوسي **BOOT** في أول 3 ثواني.

---

## الجزء 4: افتحي الـ firewall للـ ESP32 (مرة واحدة)

افتحي PowerShell **Run as Administrator** (كليك يمين على PowerShell) واكتبي:

```powershell
New-NetFirewallRule -DisplayName "PV Twin MQTT" -Direction Inbound -Protocol TCP -LocalPort 1884 -Action Allow
```

من غير الخطوة دي، الـ Serial Monitor هيكتب `[mqtt] connecting ... failed`.

---

## الجزء 5: التشغيل اليومي باللوحة الحقيقية

1. وصّلي **الحمل** باللوحة (مقاومة 16–18 Ω، 25 W أو أكتر، على heat sink).
2. افتحي Docker Desktop، وبعدين في فولدر المشروع:

   ```powershell
   docker compose up -d
   .venv\Scripts\activate
   python -m solar_pv_digital_twin.mqtt_twin
   ```

3. شغّلي الـ ESP32 (من الـ USB أو من أي مصدر 5V).
4. افتحي **http://localhost:3001**. هتلاقي قراية جديدة كل 30 ثانية.

لو عاوزة تشوفي الرسايل اللي جاية من الـ ESP32:

```powershell
docker exec pv-mosquitto mosquitto_sub -t "pv/#" -v
```

ولو عاوزة قراية كل 10 ثواني بدل 30 (مفيدة في الـ demo):

```powershell
docker exec pv-mosquitto mosquitto_pub -t pv/panel1/cmd -m "interval=10"
```

القفل في آخر اليوم: `Ctrl+C` في terminal الـ twin، وبعدين `docker compose down`. الداتا بتفضل محفوظة.

---

## لو حاجة مش شغالة

| المشكلة | الحل |
|---|---|
| الداشبورد فاضي | الـ twin شغال وكتب `subscribing`؟ عملتي `setx PV_MQTT_PORT 1884` وفتحتي terminal جديد؟ الوقت في Grafana على *Today*؟ |
| `port is already allocated` | فيه برنامج تاني ماسك الـ port. غيّري الرقم في `.env` وفي `secrets.h` |
| الـ COM port مش ظاهر | الكابل بيشحن بس، أو الـ CP210x driver مش متسطّب |
| `Connecting.....` وبعدين error | دوسي على BOOT وقت الـ upload، أو قلّلي Upload Speed |
| `[wifi] connecting to ...` ومش بيخلص | اسم أو باسورد الـ Wi-Fi غلط، أو الشبكة 5 GHz |
| `[mqtt] connecting ... failed` | الـ IP في `MQTT_HOST` اتغير، أو الـ port مش 1884، أو الـ firewall rule مش موجودة، أو Docker مقفول |
| `skipped: time not synced` | الشبكة مفيهاش إنترنت |
| `skipped: no valid temperature` | الـ DS18B20 مش متوصل صح، أو الـ 4.7 kΩ pull-up ناقصة |
| الجهد غلط | اتأكدي إن `VOLTAGE_FACTOR` هو 18.5، وعدّلي `VOLTAGE_GAIN_CORR` بالمالتيميتر. الخطوات في [firmware/README.md](firmware/README.md) |
| أوامر `docker` بتهنّج | اقفلي Docker Desktop وافتحيه تاني، واتأكدي إن فيه مساحة فاضية على C: |
