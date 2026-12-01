use alloc::vec::Vec;
#[derive(Copy, Clone, PartialEq, Eq, Debug)]
pub enum Btn {
    Up,
    Down,
    Left,
    Right,
    A,
    B,
    X,
    Y,
    L1,
    R1,
    L2,
    R2,
    Start,
    Select,
    Menu,
    VolUp,
    VolDown,
    Power,
    Lid,
}

#[derive(Copy, Clone, PartialEq, Eq, Debug)]
pub enum RawEvent {
    Down(Btn),
    Up(Btn),
}

pub type Millis = u64;

pub trait InputSource {
    /// Legacy poll API. Implementations may return an owned batch.
    fn poll(&mut self, now: Millis) -> Vec<RawEvent>;

    /// Append the next ordered batch into caller-owned storage.
    ///
    /// The caller clears/reuses the output vector. This default preserves
    /// compatibility for existing sources; bounded sources should override
    /// it to avoid creating an intermediate Vec.
    fn poll_into(&mut self, now: Millis, output: &mut Vec<RawEvent>) {
        output.extend(self.poll(now));
    }
}
