use sal_core::dbg::Dbg;
use sal_sync::services::conf::ConfDistance;

///
/// Rope representation
/// - Current rope position
/// - Segmentation of the rope
pub struct Rope {
    /// Total working length of the rope, mm.
    /// 
    /// Directly from conf: `conf.rope_deprecation.crane.rope.length`
    rope_len: f64,
    /// Camera position from the begin of the rope (hook side), mm
    camera_offset: f64,
    segment: f64,
    segment_threshold: f64,
    #[allow(unused)]
    dbg: Dbg,
}
//
//
impl Rope {
    ///
    /// Returns [RopeSegment] new instance
    /// - `rope_len` - Total working length of the rope, from conf: `conf.rope_deprecation.crane.rope.length`.
    /// - `camera_offset` - Camera position from the begin of the rope (hook side)
    /// - `segment` - Whole rope will divided by the segments for the Camera defect detection, recomended: `segment length = camera.width * 0.10..0.20`
    /// - `segment_threshold` - Acceptable camera position error in relation to exact segment position
    /// - `pos` - Position of the rope, meters
    pub fn new(parent: impl AsRef<str>, rope_len: ConfDistance, camera_offset: ConfDistance, segment: ConfDistance, segment_threshold: ConfDistance) -> Self {
        let dbg = Dbg::new(parent, "Rope");
        Self {
            rope_len: rope_len.as_mm(),
            camera_offset: camera_offset.as_mm(),
            segment: segment.as_mm(),
            segment_threshold: segment_threshold.as_mm(),
            dbg,
        }
    }
    ///
    /// Returns Rope segment index under the camera, from drum
    /// - `pos` - Rope pos, mm (from zero parking position)
    ///
    /// Returns `Some(ix)` if camera position from drum, aligned to the beginning of segment with acceptable accuracy,
    /// otherwise returns `None`
    pub fn segment_index(&self, pos: usize) -> Option<usize> {
        // rope pos in millimeters from the hook
        let pos_from_hook = pos as f64 + self.camera_offset;
        // rope pos in millimeters from the drum
        let pos_from_drum = self.rope_len - pos_from_hook;
        if pos_from_drum < 0.0 || pos_from_drum > self.rope_len {
            return None;
        }
        // Slices under current pos
        let slices = pos_from_drum / self.segment;
        // Slice index under current pos
        let ix = slices.round();
        // Current rope pos Delta in relation to exact segment position
        let delta = (slices - ix).abs() * self.segment;
        if delta <= self.segment_threshold {
            log::debug!(
                "{}.detection | Rope position at camera: {:.2} mm ({:.3} m), index {ix}, delta {:.2} mm",
                self.dbg,
                pos_from_drum,
                pos_from_drum * 0.001,
                delta,
            );
            Some(ix as usize)
        } else {
            // log::trace!("{}.segment_index | pos: {:.2}mm ({:.4}m), slices: {:.4},  delta: {:.2}mm - Skip", self.dbg, pos, pos * 0.001, slices, delta);
            None
        }
    }
}
///
/// Basic Tests
#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{Duration, Instant};
    use debugging::session::{DebugSession, LogLevel};
    use sal_sync::services::conf::ConfDistanceUnit;
    use testing::stuff::max_test_duration::TestDuration;

    ///
    /// Testing [Rope].segment_index()
    #[test]
    fn test_segment_index() {
        DebugSession::new().filter(LogLevel::Trace).init().unwrap();
        let dbg = Dbg::own("RopePos-test");
        log::debug!("\n{}", dbg);
        let test_duration = TestDuration::new(&dbg, Duration::from_secs(1));
        test_duration.run().unwrap();
        let rope_len = ConfDistance::new(1000.0, ConfDistanceUnit::Meter);
        // Camera position from the begin of the rope (hook side), meters
        let camera_offset = 3.5;
        let rope = Rope::new(
            &dbg,
            rope_len,
            ConfDistance::new(camera_offset, ConfDistanceUnit::Meter),
            ConfDistance::new(100.0, ConfDistanceUnit::Millimeter),
            ConfDistance::new(5.0, ConfDistanceUnit::Millimeter),
        );
        let test_data = [
            //       rope-pos(m)
            (01,     0.000f64,       Some(9965)),
            (02,     0.001,          Some(9965)),
            (03,     0.004,          Some(9965)),
            (04,     0.005,          Some(9965)),
            (05,     0.006,          None),
            (06,     0.050,          None),
            (06,     0.094,          None),
            (10,     0.095,          Some(9964)),
            (11,     0.096,          Some(9964)),
            (12,     0.100,          Some(9964)),
            (13,     0.101,          Some(9964)),
            (14,     0.104,          Some(9964)),
            (15,     0.105,          Some(9964)),
            (16,     0.106,          None),
            (16,     0.194,          None),
            (17,     0.195,          Some(9963)),
            (18,     0.196,          Some(9963)),
            (19,     0.200,          Some(9963)),
        ];
        // let rope_len = rope_len.as_mm().round() as usize;
        // let test_data = [
        //     //       rope-pos(m)
        //     (01,     0.000f64,       Some(rope_len - 35)),
        //     (02,     0.001,          Some(rope_len - 35)),
        //     (03,     0.004,          Some(rope_len - 35)),
        //     (04,     0.005,          Some(rope_len - 35)),
        //     (05,     0.006,          None),
        //     (06,     0.050,          None),
        //     (06,     0.094,          None),
        //     (10,     0.095,          Some(rope_len - 36)),
        //     (11,     0.096,          Some(rope_len - 36)),
        //     (12,     0.100,          Some(rope_len - 36)),
        //     (13,     0.101,          Some(rope_len - 36)),
        //     (14,     0.104,          Some(rope_len - 36)),
        //     (15,     0.105,          Some(rope_len - 36)),
        //     (16,     0.106,          None),
        //     (16,     0.194,          None),
        //     (17,     0.195,          Some(rope_len - 37)),
        //     (18,     0.196,          Some(rope_len - 37)),
        //     (19,     0.200,          Some(rope_len - 37)),
        // ];
        for (step, pos, segment_index) in test_data {
            let time = Instant::now();
            let result = rope.segment_index((pos * 1000.0).round() as usize);
            let target = segment_index;
            assert!(result == target, "{dbg} | step {step} \nresult: {:?}\ntarget: {:?}", result, target);
            log::debug!("{dbg} | step {step}  elapsed: {:?}", time.elapsed());
        }
        test_duration.exit();
    }
}
