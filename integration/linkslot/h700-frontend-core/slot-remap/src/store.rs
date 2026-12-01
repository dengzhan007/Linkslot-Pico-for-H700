//! Bounded persistence seam for Linkslot's `linkSlot/Config/controls.txt`.
//!
//! The platform owns the actual filesystem and atomic replacement. This module
//! never opens files or assumes a host path; it only defines the exact upstream
//! relative path and bounded parsing/serialization contract.

use crate::Controls;

/// Exact Linkslot 1.0.49 controls file, relative to the mounted card root.
pub const CONTROLS_CONFIG_PATH: &str = "linkSlot/Config/controls.txt";

/// Enough for the global map and all six known per-platform sections.
pub const DEFAULT_CONTROLS_BUFFER_CAPACITY: usize = 4096;

/// A bounded read either returns the complete file or reports that it did not fit.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ControlsReadError<E> {
    Backend(E),
    TooLarge,
}

/// Why a controls load produced the returned map.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ControlsLoadStatus<E> {
    Loaded,
    /// Matches upstream behavior: unreadable/missing files use stock defaults.
    DefaultedReadError(E),
    DefaultedTooLarge,
    DefaultedInvalidUtf8,
}

/// Result of loading a controls file, retaining the fallback reason for diagnostics.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ControlsLoadResult<E> {
    pub controls: Controls,
    pub status: ControlsLoadStatus<E>,
}

/// Read-only capability for loading controls from a mounted storage backend.
///
/// `read_bounded` must not return a truncated prefix as success: return
/// `TooLarge` when the complete file cannot fit. The implementation must
/// constrain the relative path beneath the configured card root.
pub trait ControlsConfigReader {
    type Error;

    fn read_bounded(
        &mut self,
        relative_path: &str,
        output: &mut [u8],
    ) -> Result<usize, ControlsReadError<Self::Error>>;
}

/// Optional write capability for persisting a changed controls map.
///
/// Implementations must create parent directories as needed and replace the
/// target only after the complete new contents have been written and flushed.
/// The preferred implementation is temp-file + flush + atomic rename. A
/// read-only filesystem must not implement this trait.
pub trait ControlsConfigWriter {
    type Error;

    fn write_atomic(
        &mut self,
        relative_path: &str,
        contents: &[u8],
    ) -> Result<(), Self::Error>;
}

/// Convenience marker for a backend that supports both read and atomic write.
pub trait ControlsConfigIo: ControlsConfigReader + ControlsConfigWriter {}

impl<T: ControlsConfigReader + ControlsConfigWriter> ControlsConfigIo for T {}

/// Load the Linkslot controls model using caller-owned scratch memory.
///
/// This does not allocate. Missing/unreadable, oversized or non-UTF-8 files
/// produce the same stock-default fallback as Linkslot while preserving a
/// diagnostic status. Callers should provide at least
/// `DEFAULT_CONTROLS_BUFFER_CAPACITY` bytes.
pub fn load_controls<I: ControlsConfigReader>(
    io: &mut I,
    scratch: &mut [u8],
) -> ControlsLoadResult<I::Error> {
    match io.read_bounded(CONTROLS_CONFIG_PATH, scratch) {
        Ok(length) if length <= scratch.len() => match core::str::from_utf8(&scratch[..length]) {
            Ok(text) => ControlsLoadResult {
                controls: Controls::parse_config(text),
                status: ControlsLoadStatus::Loaded,
            },
            Err(_) => ControlsLoadResult {
                controls: Controls::default(),
                status: ControlsLoadStatus::DefaultedInvalidUtf8,
            },
        },
        Ok(_) | Err(ControlsReadError::TooLarge) => ControlsLoadResult {
            controls: Controls::default(),
            status: ControlsLoadStatus::DefaultedTooLarge,
        },
        Err(ControlsReadError::Backend(error)) => ControlsLoadResult {
            controls: Controls::default(),
            status: ControlsLoadStatus::DefaultedReadError(error),
        },
    }
}

/// Persist a controls map through the platform's atomic file-replacement path.
///
/// Serialization allocates a `String`; call only after the LK heap is ready.
/// The input event loop never calls this function.
pub fn save_controls<I: ControlsConfigWriter>(
    io: &mut I,
    controls: &Controls,
) -> Result<(), I::Error> {
    let text = controls.to_config_string();
    io.write_atomic(CONTROLS_CONFIG_PATH, text.as_bytes())
}

#[cfg(test)]
mod tests {
    use super::*;
    use alloc::{string::String, vec, vec::Vec};
    use crate::{Binding, Device, GameButton, Modifier};
    use slot_model::Platform;

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    enum MockError {
        NotFound,
        WriteFailed,
    }

    #[derive(Default)]
    struct MemoryIo {
        path: Option<String>,
        data: Vec<u8>,
        exists: bool,
        fail_write: bool,
        atomic_write_called: bool,
    }

    impl ControlsConfigReader for MemoryIo {
        type Error = MockError;

        fn read_bounded(
            &mut self,
            relative_path: &str,
            output: &mut [u8],
        ) -> Result<usize, ControlsReadError<Self::Error>> {
            self.path = Some(String::from(relative_path));
            if !self.exists {
                return Err(ControlsReadError::Backend(MockError::NotFound));
            }
            if self.data.len() > output.len() {
                return Err(ControlsReadError::TooLarge);
            }
            output[..self.data.len()].copy_from_slice(&self.data);
            Ok(self.data.len())
        }
    }

    impl ControlsConfigWriter for MemoryIo {
        type Error = MockError;

        fn write_atomic(
            &mut self,
            relative_path: &str,
            contents: &[u8],
        ) -> Result<(), Self::Error> {
            self.path = Some(String::from(relative_path));
            if self.fail_write {
                return Err(MockError::WriteFailed);
            }
            self.data.clear();
            self.data.extend_from_slice(contents);
            self.exists = true;
            self.atomic_write_called = true;
            Ok(())
        }
    }

    /// Deliberately implements only ControlsConfigReader, mirroring the
    /// current H700 read-only FAT VFS backend.
    struct ReadOnlyMemoryIo {
        path: Option<String>,
        data: Vec<u8>,
    }

    impl ControlsConfigReader for ReadOnlyMemoryIo {
        type Error = MockError;

        fn read_bounded(
            &mut self,
            relative_path: &str,
            output: &mut [u8],
        ) -> Result<usize, ControlsReadError<Self::Error>> {
            self.path = Some(String::from(relative_path));
            if self.data.len() > output.len() {
                return Err(ControlsReadError::TooLarge);
            }
            output[..self.data.len()].copy_from_slice(&self.data);
            Ok(self.data.len())
        }
    }

    #[test]
    fn load_uses_the_exact_linkslot_config_path_and_parses_bindings() {
        let mut io = MemoryIo {
            data: b"a=b\nstart=select+x\n".to_vec(),
            exists: true,
            ..MemoryIo::default()
        };
        let mut scratch = [0u8; DEFAULT_CONTROLS_BUFFER_CAPACITY];
        let result = load_controls(&mut io, &mut scratch);

        assert_eq!(io.path.as_deref(), Some(CONTROLS_CONFIG_PATH));
        assert_eq!(result.status, ControlsLoadStatus::Loaded);
        assert_eq!(result.controls.game(GameButton::A), Some(Binding::plain(Device::B)));
        assert_eq!(
            result.controls.game(GameButton::Start),
            Some(Binding::with(Modifier::Select, Device::X))
        );
    }

    #[test]
    fn read_only_backend_can_load_controls_without_implementing_write() {
        let mut io = ReadOnlyMemoryIo {
            path: None,
            data: b"a=b\n".to_vec(),
        };
        let mut scratch = [0u8; DEFAULT_CONTROLS_BUFFER_CAPACITY];
        let result = load_controls(&mut io, &mut scratch);

        assert_eq!(io.path.as_deref(), Some(CONTROLS_CONFIG_PATH));
        assert_eq!(result.status, ControlsLoadStatus::Loaded);
        assert_eq!(result.controls.game(GameButton::A), Some(Binding::plain(Device::B)));
    }

    #[test]
    fn missing_file_falls_back_to_default_and_keeps_the_io_error() {
        let mut io = MemoryIo::default();
        let mut scratch = [0u8; DEFAULT_CONTROLS_BUFFER_CAPACITY];
        let result = load_controls(&mut io, &mut scratch);

        assert_eq!(result.status, ControlsLoadStatus::DefaultedReadError(MockError::NotFound));
        assert_eq!(result.controls, Controls::default());
    }

    #[test]
    fn oversized_file_is_rejected_as_a_whole_not_parsed_as_a_prefix() {
        let mut io = MemoryIo {
            data: b"a=b\nstart=none\n".to_vec(),
            exists: true,
            ..MemoryIo::default()
        };
        let mut scratch = [0u8; 3];
        let result = load_controls(&mut io, &mut scratch);

        assert_eq!(result.status, ControlsLoadStatus::DefaultedTooLarge);
        assert_eq!(result.controls, Controls::default());
    }

    #[test]
    fn invalid_utf8_falls_back_to_default() {
        let mut io = MemoryIo {
            data: vec![0xff, 0xfe],
            exists: true,
            ..MemoryIo::default()
        };
        let mut scratch = [0u8; 8];
        let result = load_controls(&mut io, &mut scratch);

        assert_eq!(result.status, ControlsLoadStatus::DefaultedInvalidUtf8);
        assert_eq!(result.controls, Controls::default());
    }

    #[test]
    fn save_uses_atomic_backend_and_round_trips_platform_sections() {
        let mut controls = Controls::default();
        controls.set_game(GameButton::A, Some(Binding::plain(Device::B)));
        controls.seed_platform(Platform::Gba);
        controls.set_game_for(
            Some(Platform::Gba),
            GameButton::Start,
            Some(Binding::with(Modifier::Button(Device::A), Device::B)),
        );
        let mut io = MemoryIo::default();
        save_controls(&mut io, &controls).unwrap();

        assert_eq!(io.path.as_deref(), Some(CONTROLS_CONFIG_PATH));
        assert!(io.atomic_write_called);
        let mut scratch = [0u8; DEFAULT_CONTROLS_BUFFER_CAPACITY];
        let loaded = load_controls(&mut io, &mut scratch);
        assert_eq!(loaded.status, ControlsLoadStatus::Loaded);
        assert_eq!(loaded.controls, controls);
        assert_eq!(
            loaded.controls.effective(Platform::Gba).game(GameButton::Start),
            Some(Binding::with(Modifier::Button(Device::A), Device::B))
        );
    }

    #[test]
    fn write_error_is_propagated_to_the_settings_owner() {
        let mut io = MemoryIo { fail_write: true, ..MemoryIo::default() };
        assert_eq!(
            save_controls(&mut io, &Controls::default()),
            Err(MockError::WriteFailed)
        );
        assert!(!io.atomic_write_called);
    }
}
