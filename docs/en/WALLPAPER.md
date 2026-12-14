# Wallpaper Engine wallpaper

`wallpaper/diy-clock-object/`: a web wallpaper: time and date as a JavaScript object with a nested `indoor`
block (temperature, humidity, pressure from the clock).

```js
let clock = {
    hour: 11, minute: 25, second: 24, day: 14, month: "December", year: 2026,
    indoor: { temperature: 25.9, humidity: 29, pressure: 741 }
};
```

* The time comes from the computer, the readings from the clock: `GET http://diyclock.local/api/public`
  (needs ESP32 app version 5+; the request returns only the public readings and allows reading from any page).
* If the clock is unreachable, `indoor` is `null` with a comment; nothing else breaks.
* Settings (7 themes, size and font, month-name language, 12-hour mode, `const`, position, which fields are
  visible, data source address and period) are in Wallpaper Engine's properties window.

Installation: copy the `diy-clock-object` folder to `…\steamapps\common\wallpaper_engine\projects\myprojects\`.

Check without Wallpaper Engine: open `index.html` in a browser; URL parameters `?theme=dracula&lang=uk&feed=<url>`.
Screenshot in Chromium: `chromium --headless=new --window-size=1920,1080 --virtual-time-budget=6000 --screenshot=out.png "file:///…/index.html"`.
