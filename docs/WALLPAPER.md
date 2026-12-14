# Шпалери для Wallpaper Engine

`wallpaper/diy-clock-object/`: веб-шпалери: час і дата як JavaScript-об'єкт зі вкладеним блоком `indoor`
(температура, вологість, тиск з годинника).

```js
let clock = {
    hour: 11, minute: 25, second: 24, day: 14, month: "December", year: 2026,
    indoor: { temperature: 25.9, humidity: 29, pressure: 741 }
};
```

* Час береться з комп'ютера, датчики з годинника: `GET http://diyclock.local/api/public` (потрібна програма
  ESP32 версії 5+; запит віддає лише чотири показники й дозволяє читання з будь-якої сторінки).
* Якщо годинник недоступний, `indoor` буде `null` з коментарем, більше нічого не ламається.
* Налаштування (7 тем, розмір і шрифт, мова назв місяців, 12 годин, `const`, позиція, видимість полів,
  адреса джерела даних і період) доступні у вікні властивостей Wallpaper Engine.

Установлення: скопіювати теку `diy-clock-object` у `…\steamapps\common\wallpaper_engine\projects\myprojects\`.

Перевірка без Wallpaper Engine: відкрити `index.html` у браузері; параметри адресного рядка `?theme=dracula&lang=uk&feed=<url>`.
Знімок у Chromium: `chromium --headless=new --window-size=1920,1080 --virtual-time-budget=6000 --screenshot=out.png "file:///…/index.html"`.
