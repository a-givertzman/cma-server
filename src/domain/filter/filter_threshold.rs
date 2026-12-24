use std::time::Instant;

use super::filter::Filter;
pub trait ToF64 {
    fn to_f64(self) -> f64;
}
impl ToF64 for i8 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for i16 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for i32 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for i64 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for u8 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for u16 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for u32 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for u64 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for usize { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for isize { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for f32 { fn to_f64(self) -> f64 { self as f64 } }
impl ToF64 for f64 { fn to_f64(self) -> f64 { self } }
///
/// Фильтром значимых изменений 
/// - с абсолютной зоной нечувствительности, если `factor` не указан (`factor == 0.0`)
/// - с накоплением ошибки, если `factor` указан (`factor > 0.0`)
#[derive(Debug, Clone)]
pub struct FilterThreshold<T> {
    initial: Option<T>,
    /// Предыдущее входное значение.
    prev: f64,
    /// Время получения предыдущего значения.
    prev_t: f64,
    /// Последнее зарегистрированное значение.
    last: Option<T>,
    /// Счетчик текущего времени.
    time: Option<Instant>,
    /// Порог нечувствительности.
    threshold: f64,
    /// Коэффициент усиления интегратора (скорости накопления) `1/сек`.
    rate_per_sec: f64,
    /// Интегральная сумма отклонения сигнала.
    /// Сбрасывается при регистрации и при возврате в зону шума.
    acc: f64,
    /// Зона нечувствительности шума (Noise Deadband).
    noise_floor: f64,
    /// Максимально допустимый интервал между регистрацией значений.
    max_dt: f64,
}
//
// 
impl<T: Copy + ToF64> FilterThreshold<T> {
    /// Это максимальная доля пути к порогу, которую фильтр имеет право пройти за
    /// один такт после долгой паузы (если сама delta меньше прямого порога threshold).
    /// 
    /// | Значение    | Поведение фильтра после паузы                                                                   |
    /// | ---         | ---                                                                                             |
    /// | 0.1 .. 0.2  | Консервативное (защита от всплесков): после паузы требует 5–10 тактов для подтверждения тренда  |
    /// | 0.25 .. 0.5 | Сбалансированное: требует 2–4 такта. Оптимально для большинства технологических параметров      |
    /// | k >= 1.0    | Слишком мягкое: любое отклонение близкое к порогу пробьет интегратор за 1 такт после паузы (смысл защиты теряется) |
    /// 
    const K_MAX_DT: f64 = 0.4;
    ///
    /// Относительный порог отсечки фонового шума (доля от `threshold`).
    /// 
    /// Отклонения `|last - prev| <= threshold * NOISE_FLOOR_RATIO`
    /// игнорируются интегратором и не накапливают ошибку.
    ///
    /// Это коэффициент зоны нечувствительности шума — безразмерный параметр (`0.0 .. 0.5`),
    /// определяющий ширину симметричной зоны вокруг последнего зарегистрированного значения (`last`),
    /// внутри которой отклонения сигнала считаются фоновым шумом измерительного канала и не передаются в интегратор накопления ошибки.
    /// 
    /// **Регламент выбора**:
    /// - `0.0` — для идеальных цифровых сигналов и счетчиков;
    /// - `0.01..0.02` — для точных измерений и балансового учета;
    /// - `0.05` — стандарт для большинства аналоговых датчиков (T, P, F, L);
    /// - `0.10..0.20` — для сильно зашумленных каналов с пульсациями.
    const NOISE_FLOOR_RATIO: f64 = 0.08;
    ///
    /// Returns [FilterThreshold<T>] new instance
    /// - `T` - Type of the Filter Item
    /// - `initial` - To be stored as start value
    /// - `threshold` - Абсолютный порог регистрации / Deadband. Неотрицательная величина (`>= 0.0`), выраженная в инженерных единицах измеряемого параметра (например, `°C`, `бар`, `м³/ч`, `мм`).
    /// - `rate_per_sec` - Скорость интегрального накопления, если `> 0.0`. Это доля порога (`threshold`),
    /// накапливаемая за 1 секунду при отклонении сигнала, равном `1.0 * threshold` (или в пересчете на единицу отклонения — скорость роста ошибки в секунду).
    ///     - `0.0` (по умолчанию для дискретных/быстрых тегов): Интегральное накопление отключено. Фильтр работает по абсолютному изменению (`|last - value| > threshold`).
    ///     - `0.01` (`1 %`) порога в секунду): Медленное накопление (аналог tau = 100 с). Подходит для инерционных процессов (температура в больших объемах, уровень в крупных резервуарах).
    ///     - `0.05 .. 0.1` (`5 % .. 10 %`) порога в секунду): Средняя скорость накопления (аналог tau = 10–20 с). Подходит для давления, расхода, токов.
    ///     - `0.5 .. 1.0` (`50 % .. 100 %`) порога в секунду): Агрессивное накопление (аналог tau = 1–2 с). Быстро «дожимает» даже небольшие отклонения в базу.
    pub fn new(initial: Option<T>, threshold: f64, rate_per_sec: f64) -> Self {
        let threshold = threshold.max(0.0);
        let rate_per_sec = rate_per_sec.max(0.0);
        let max_dt = (Self::K_MAX_DT / rate_per_sec)
            // Защита от NaN и огромных max_dt
            .clamp(0.0, 240.0);
        Self {
            initial: initial,
            prev: initial.map_or(0.0, |v| v.to_f64()),
            last: initial,
            prev_t: 0.0,
            time: initial.map(|_| Instant::now()),
            threshold, 
            rate_per_sec,
            acc: 0.0,
            noise_floor: threshold * Self::NOISE_FLOOR_RATIO,
            max_dt,
        }
    }
    ///
    /// Returns [FilterThreshold<T>] instance with updated `threshold`, keeping the state
    /// - `threshold` - Абсолютный порог регистрации / Deadband. Неотрицательная величина (`>= 0.0`), выраженная в инженерных единицах измеряемого параметра (например, `°C`, `бар`, `м³/ч`, `мм`).
    pub fn with_threshold(&self, threshold: f64) -> Self {
        let threshold = threshold.max(0.0);
        Self {
            prev: self.prev,
            initial: self.initial,
            last: self.last,
            prev_t: self.prev_t,
            time: self.time,
            threshold, 
            rate_per_sec: self.rate_per_sec,
            acc: self.acc,
            noise_floor: threshold * Self::NOISE_FLOOR_RATIO,
            max_dt: self.max_dt,
        }
    }
    ///
    /// Returns [FilterThreshold<T>] instance with updated `factor`, keeping the state
    /// - `rate_per_sec` - Скорость интегрального накопления, если `> 0.0`. Это доля порога (`threshold`),
    /// накапливаемая за 1 секунду при отклонении сигнала, равном `1.0 * threshold` (или в пересчете на единицу отклонения — скорость роста ошибки в секунду).
    ///     - `0.0` (по умолчанию для дискретных/быстрых тегов): Интегральное накопление отключено. Фильтр работает по абсолютному изменению (`|last - value| > threshold`).
    ///     - `0.01` (`1 %`) порога в секунду): Медленное накопление (аналог tau = 100 с). Подходит для инерционных процессов (температура в больших объемах, уровень в крупных резервуарах).
    ///     - `0.05 .. 0.1` (`5 % .. 10 %`) порога в секунду): Средняя скорость накопления (аналог tau = 10–20 с). Подходит для давления, расхода, токов.
    ///     - `0.5 .. 1.0` (`50 % .. 100 %`) порога в секунду): Агрессивное накопление (аналог tau = 1–2 с). Быстро «дожимает» даже небольшие отклонения в базу.
    pub fn with_factor(&self, rate_per_sec: f64) -> Self {
        let rate_per_sec = rate_per_sec.max(0.0);
        let max_dt = (Self::K_MAX_DT / rate_per_sec)
            // Защита от NaN и огромных max_dt
            .clamp(0.0, 240.0);
        Self {
            prev: self.prev,
            initial: self.initial,
            last: self.last,
            prev_t: self.prev_t,
            time: self.time,
            threshold: self.threshold, 
            rate_per_sec,
            acc: self.acc,
            noise_floor: self.noise_floor,
            max_dt,
        }
    }
    ///
    /// Resets the state to the initial, keeping `threshold` and `factor`
    pub fn reset(&mut self) {
        self.prev = self.initial.map_or(0.0, |v| v.to_f64());
        self.time = self.initial.map(|_| Instant::now());
        self.last = self.initial;
        self.prev_t = 0.0;
        self.acc = 0.0;
    }
}
//
impl<T: Copy + ToF64 + std::fmt::Debug> Filter for FilterThreshold<T> {
    type Item = T;
    //
    //
    fn add(&mut self, value: Self::Item) -> Option<Self::Item> {
        let value_f = value.to_f64();
        if !value_f.is_finite() {
            return None;
        }
        let t = match self.time.as_ref() {
            Some(t) => t.elapsed().as_secs_f64(),
            None => {
                self.time = Some(Instant::now());
                0.0
            }
        };
        let last_t = self.prev_t;
        self.prev_t = t;
        let Some(last) = self.last else {
            self.last = Some(value);
            self.prev = value_f;
            return Some(value);
        };
        let prev_f = self.prev;
        self.prev = value_f;
        let diff = (last.to_f64() - value_f).abs();
        if diff > self.threshold {
            self.last = Some(value);
            self.acc = 0.0;
            return Some(value);
        }
        if self.rate_per_sec > 0.0 {
            let dt = (t - last_t).clamp(0.0, self.max_dt);
            let delta = last.to_f64() - prev_f;
            if delta.abs() > self.noise_floor {
                self.acc += delta * dt * self.rate_per_sec;
            }
            // Сигнал вернулся в зону шума вокруг last — накопленный заряд сбрасывается
            if diff <= self.noise_floor {
                self.acc = 0.0;
            }
            if self.acc.abs() > self.threshold {
                self.last = Some(value);
                self.acc = 0.0;
                return Some(value);
            }
        }
        None
    }
    //
    fn last(&self) -> Option<Self::Item> {
        self.last
    }
}
///
/// Basic tests
#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, Instant};

    /// Первый вызов возвращает значение; `initial` работает как база
    #[test]
    fn test_first_value_and_initial() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 1.0);
        assert_eq!(f.add(3.0), Some(3.0));
        assert_eq!(f.last(), Some(3.0));

        let mut f = FilterThreshold::<f64>::new(Some(0.0), 10.0, 1.0);
        assert_eq!(f.add(15.0), Some(15.0));
    }

    /// Строгое сравнение: `threshold = 0` пропускает только реальные изменения
    #[test]
    fn test_zero_threshold() {
        let mut f = FilterThreshold::<f64>::new(None, 0.0, 0.0);
        assert_eq!(f.add(1.0), Some(1.0));
        assert_eq!(f.add(1.0), None);
        assert_eq!(f.add(1.5), Some(1.5));
    }

    /// Граница абсолютного порога: `|last - value| == threshold` не срабатывает
    #[test]
    fn test_abs_threshold_strict() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 1.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(11.0), Some(11.0));
        assert_eq!(f.add(1.0), None);      // |11 - 1| == threshold
        assert_eq!(f.add(0.5), Some(0.5)); // |11 - 0.5| > threshold
    }

    /// NaN не меняет состояние фильтра
    #[test]
    fn test_nan() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 0.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(f64::NAN), None);
        assert_eq!(f.last(), Some(0.0));
        assert_eq!(f.add(5.0), None);
        assert_eq!(f.add(11.0), Some(11.0));
    }

    /// Выдача — по текущему значению, а не по предыдущему (prev)
    #[test]
    fn test_output_is_next() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 1.0);
        assert_eq!(f.add(0.0), Some(0.0));
        std::thread::sleep(Duration::from_millis(10));
        assert_eq!(f.add(15.0), Some(15.0));
        assert_eq!(f.last(), Some(15.0));
    }

    /// Шум в пределах noise_floor не накапливается
    #[test]
    fn test_noise_floor() {
        // noise_floor = 10 * 0.08 = 0.8
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 100.0);
        assert_eq!(f.add(0.0), Some(0.0));
        for _ in 0..20 {
            std::thread::sleep(Duration::from_millis(3));
            assert_eq!(f.add(0.5), None);
            std::thread::sleep(Duration::from_millis(3));
            assert_eq!(f.add(0.0), None);
        }
        assert_eq!(f.acc, 0.0);
    }

    /// З-8: возврат в зону шума вокруг last сбрасывает накопленный заряд
    #[test]
    fn test_acc_reset_on_return() {
        // threshold 10, rate 10 → max_dt = 0.4 / 10 = 40 мс
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 10.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(5.0), None); // prev = 5
        std::thread::sleep(Duration::from_millis(100));
        assert_eq!(f.add(5.0), None); // delta = 0 - 5, dt = 40 мс → acc = -2
        assert!((f.acc + 2.0).abs() < 1e-9, "acc: {}", f.acc);
        std::thread::sleep(Duration::from_millis(3));
        assert_eq!(f.add(0.0), None); // |0 - 0| <= noise_floor → acc = 0
        assert_eq!(f.acc, 0.0);
    }

    /// max_dt ограничивает приращение после долгой паузы
    #[test]
    fn test_max_dt() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 10.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(5.0), None);
        std::thread::sleep(Duration::from_millis(200));
        assert_eq!(f.add(5.0), None);
        assert!((f.acc + 2.0).abs() < 1e-9, "acc: {}", f.acc);
    }

    /// reset сбрасывает состояние, сохраняя threshold и factor
    #[test]
    fn test_reset() {
        let mut f = FilterThreshold::<f64>::new(Some(0.0), 10.0, 1.0);
        assert_eq!(f.add(15.0), Some(15.0));
        f.reset();
        assert_eq!(f.last(), Some(0.0));
        assert_eq!(f.acc, 0.0);
        assert_eq!(f.add(5.0), None);
        assert_eq!(f.add(15.0), Some(15.0));
    }

    /// with_threshold сохраняет состояние и пересчитывает noise_floor
    #[test]
    fn test_with_threshold() {
        let mut f = FilterThreshold::<f64>::new(None, 10.0, 0.0);
        assert_eq!(f.add(0.0), Some(0.0));
        let mut f2 = f.with_threshold(4.0);
        assert_eq!(f2.noise_floor, 4.0 * FilterThreshold::<f64>::NOISE_FLOOR_RATIO);
        assert_eq!(f2.last(), Some(0.0));
        assert_eq!(f2.add(5.0), Some(5.0));
    }

    /// factor: без времени не накапливается, со временем срабатывает (положительное отклонение)
    #[test]
    fn test_factor_accumulates_pos() {
        // threshold 1.0, rate 100 → T = 1.0 / (0.9 * 100) ≈ 11 мс, max_dt = 4 мс
        let mut f = FilterThreshold::<f64>::new(None, 1.0, 100.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(0.9), None); // dt ≈ 0 → накопления нет
        let start = Instant::now();
        let mut out = None;
        while start.elapsed() < Duration::from_secs(2) {
            std::thread::sleep(Duration::from_millis(2));
            if let Some(v) = f.add(0.9) {
                out = Some(v);
                break;
            }
        }
        assert_eq!(out, Some(0.9), "не сработал за 2 с");
    }

    /// factor: отрицательное отклонение
    #[test]
    fn test_factor_accumulates_neg() {
        let mut f = FilterThreshold::<f64>::new(None, 1.0, 100.0);
        assert_eq!(f.add(0.0), Some(0.0));
        assert_eq!(f.add(-0.9), None);
        let start = Instant::now();
        let mut out = None;
        while start.elapsed() < Duration::from_secs(2) {
            std::thread::sleep(Duration::from_millis(2));
            if let Some(v) = f.add(-0.9) {
                out = Some(v);
                break;
            }
        }
        assert_eq!(out, Some(-0.9), "не сработал за 2 с");
    }
}
