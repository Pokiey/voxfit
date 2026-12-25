# Check JSON · schema_version 0.1

On success, `--json` writes a UTF-8 object. Field names use snake_case. The language and `--detail` options only affect the terminal output. Every value that cannot be measured is JSON `null`; the bilingual message of that check gives the reason. On failure the exit code is 2 and any existing JSON file is left unchanged.

## Top-level object

|Field|Type and content|
|---|---|
|schema_version, tool_version|Strings: the schema version and the program version|
|config_snapshot|Object recording [all detection and advice thresholds read for this run](../src/voxfit/thresholds.toml). See also each check's validation|
|input|File and analysis channel information. The boolean missing_pad is true only when the final WAV data chunk has an odd byte count, holds whole frames and lacks the pad byte. The RIFF length must still match the file size.|
|lossy|Encoding properties, see the table below|
|checks|Array of checks|
|verdict|Object. `status` aggregates only the checks eligible for the verdict, `message` is the bilingual verdict and `tasks` holds at most 3 deduplicated bilingual suggestions|

Every bilingual object has the strings `zh` and `en`. When nothing needs to be done, the advice is two empty strings. Severity from lowest to highest is `ok` ✓, `fix` ●, `review` ⚠, `retake` ✗. Read format, timing and analysis channel notes together with input and lossy.

Each check's `validation` records its [validation level](../src/voxfit/config.py). `measured` (objective measurement) and `conclusion` (listening checks that passed validation) take part in the overall verdict, message and tasks. A triggered `hint` is shown under "Listen"; untriggered spectral estimates and lossy peak, full-scale and flat-top checks are shown under "Reference only". `reference` is listed as reference information only in the detailed text report. Both have empty advice fields; the JSON keeps the raw status, values and events. Checks that cannot be measured or have low confidence remain `na` and do not affect the verdict. Check status and validation level are different things: downstream consumers must not derive a verdict from the highest severity across all checks.

When no eligible check is available, or only passing checks exist and the overall all-clear has not met its threshold, `verdict.status` is `na` and the lossless message reads "No validated problems found". Sample peak and true peak share one whole-track gain suggestion. Raw floating-point over events stay in the JSON. Noise advice only suggests a noise reduction plugin. `background` is added only when the measured pause SNR of lossless input is below 35 dB; its value is the SNR and it is a hint.

**Noise method.** When valid pauses total at least 1 second, `pause` is used. Below 1 second (including no pauses, short pauses and pauses of digital zero only), `spectral` is attempted. The estimate uses band statistics within the effective bandwidth and stable peaks within ±0.5 Hz of 50 / 60 Hz and their second to fourth harmonics. It never triggers `background` and does not enter the verdict or tasks. Brown noise can be severely underestimated. Breathy voice, steady 50 / 60 Hz bass without vibrato and sustained tones inside the harmonic search range may be mistaken for noise. The estimate cannot establish the source of background sound.

**Noise reduction level.** `value.denoise_level` of the `noise` check is `none` (not needed), `light`, `medium` or `strong`. It is `null` when it cannot be determined or when lossy input has low confidence. The unrounded noise level and the SNR are graded separately and the stronger grade is used. The `denoise_*` settings in the configuration only affect the suggestion. They do not change the check's status or validation level, and an `ok` check can still carry an optional noise reduction suggestion. The level is a suggestion only. When measured lossless pause noise exceeds the limit, the suggestion stays in `advice`; for other gradable cases it is given inside `message` and no task is added.

### input

- For stereo input, `possible_mix` is true only when the left/right correlation can be computed and exceeds 0.999. It only affects a hint. The field is omitted for mono.
- `format` and `subtype` are the soundfile container and encoding names. `sample_rate` is an integer in Hz, `channels` is 1 or 2 and `duration_s` is the decoded length in seconds.
- `sha256` is the lowercase hexadecimal digest of all bytes of the original file. `suffix` is the lowercase extension including the dot (an empty string when there is none) and `suffix_mismatch` is a boolean.
- `analysis_channel` is `M` (mono), `mix` (average of both channels), `L` or `R`. The latter two mean the louder channel was chosen because the correlation is below 0.5, cannot be computed or the levels differ by more than 6 dB; at equal level the left channel is used. This choice is used only for sibilance, room and cutoff estimates.

### lossy

Lossless files contain only `is_lossy: false`. MP3 files have true plus the fields below.

|Field|Meaning|
|---|---|
|bitrate_mode, bitrate_source, bitrate_kbps|Mode CBR / ABR / VBR / unknown, source extra_info or estimated, value in kbps. For ABR this is the target. The estimate divides the file bits excluding ID3v2 by the decoded duration and 1000|
|id3v2_bytes|Bytes taken by the leading ID3v2 tag|
|header, has_xing, has_lame|Xing, Info or null; whether a Xing or Info frame exists; whether LAME was found at the tag position|
|timing_warning|True when there is no Xing/Info header; times may be shifted late by about 25 ms|
|warning|Bilingual warning that lossy compression may erase clipping evidence, recommending the original WAV|
|audio_frames, declared_frames|MPEG audio frames counted by a frame scan, and the frame count declared in the header (null without a header). Neither includes tag frames|
|info_frames, decoded_frames, info_delta_samples|Samples per channel predicted by the decoder and actually read, and the former minus the latter. Without a header, the decoded length is checked against the MPEG frame count and the difference is only recorded|
|cutoff_hz, cutoff_confidence|High-frequency cutoff or null, and the estimate's confidence|

### Each element of checks

`id` identifies the check. `evidence_level` is measurement, indicator or estimate. `confidence` is high, medium, low or null (not rated). `status` uses the same enumeration as the verdict. `message` and `advice` are the bilingual data description and suggestion. `degraded_by_lossy` means the judgement is affected by lossy compression. MP3 level measurements always describe the decoded PCM.

**Downstream consumers must also check `lossy.is_lossy`.** For MP3, dc, rms and lufs are measured directly on the decoded PCM. `sample_peak`, `true_peak`, `clipping` and `flat_top` are marked `degraded_by_lossy=true` and are hints only. When no full-scale run or flat top is found, the status is na, and both the default and detailed text reports show the corresponding "cannot determine" note under "Reference only". Flat tops on lossless input are also hints only; their segments are kept but do not affect the verdict. When a lossless recording level is too high and no full-scale clipping is found, the suggested attenuation in dB is the sample peak plus 6.

`channel` is M, L, R, L+R, mix or null (whole signal, per-channel mapping or no events). See the table for `value` and `unit`. `events` is [] when there are none. The text report shows at most 10 locations per check, with times rounded to milliseconds. The JSON keeps all events and raw seconds.

|id|value|unit|
|---|---|---|
|sample_peak, true_peak|Peak of the channel with the highest amplitude|dBFS, dBTP|
|dc|Signed mean of the channel with the largest absolute offset. Currently reference; does not enter the verdict or tasks|FS|
|rms|Object of values keyed by M or L and R; null for a silent channel|dBFS|
|lufs|K-weighted channel power sum, two-stage gated integration|LUFS|
|clipping, flat_top, float_over|Object with count and duration_s (sum of event spans). channel is the one with the longest total detected duration, or L+R when all events are paired. float_over applies only to floating-point WAV|events|
|sibilance, plosive|Number of events|events|
|noise|Object with noise_dbfs, snr_db, method and denoise_level. pause is a pause measurement, spectral is a spectral estimate (hint). When neither is available all four are null|dBFS/dB|
|reverb|Object with category (dry / medium / wet or null) and slope_db_s (median slope or null)|dB/s|
|hf_cutoff|MP3 only; null when broadband evidence is insufficient|Hz|

Every event has `start_s` and `end_s` measured from the start of decoding (seconds, half-open interval), `channel` and a numeric `severity`. For clipping, flat-top and float-over events the severity is the span in samples. Full-scale and flat-top events are each deduplicated over overlapping intervals on the same channel. Left and right events that overlap or are at most 1 ms apart are paired one to one, preferring the most overlap, the shortest gap and the closest start. A paired event runs from the earliest start to the latest end, is labeled L+R and records the samples actually detected per channel in `channel_samples`. Float-over events are still counted per channel.

Sibilance events no more than `sibilance_merge_ms` apart (20 ms by default) are merged, and the center frequency is averaged over the matching frames only. Sibilance events also carry `center_hz`; their severity is the amount by which the maximum energy ratio within the event exceeds the threshold, where 0.1 means 10 percentage points. Reverb events give the phrase ranges used for the estimate, and their severity is the tail slope in dB/s. The reverb category is a heuristic estimate and must not be treated as a measured RT60.

### Segments and plosives

`clipping` and `flat_top` also contain a `segments` array; the original `events` are kept. The text report lists at most 10 segments for each. Each segment has `start_s`, `end_s`, `channel`, `count`, `total_ms` (sum of event durations, excluding gaps), `longest_ms` and `status`. By default, events of the same kind separated by no more than 50 ms form one segment. A segment with a total under 5 ms and no single event longer than 1 ms is fix; other full-scale segments are retake. Flat tops and suspected clipping in lossy audio are at most review. The check takes the most severe segment. The array is empty when there are no events.

`plosive` is an indicator and uses `input.analysis_channel`. An event's `severity` is the low-frequency increase in dB over the louder side of the surrounding background, `low_dbfs` is the highest low-frequency window RMS level and `clipped` means the event overlaps a full-scale event. An event's `status` is fix or review. All of these settings are in `config_snapshot` and are not yet calibrated.

### Limits of gain advice

When there are only isolated full-scale touches and the peak exceeds the limit, the whole-track gain advice and the touches are combined into one `clipping.advice` suggestion; the peak checks keep their measurements and status. Float-over events and actual full-scale events are counted separately, and sustained clipping keeps its own grade. When no full-scale clipping is found and the sample peak is at most −6 dBFS but the true peak exceeds 0 dBTP, the advice only says to lower the whole track and gives no negative attenuation amount. If plosives or excess low end are also present, a suggestion to lower the input gain or move slightly away from the microphone next time is still added.

### Visualization and event counts

The optional `--visual` reads the same analysis result and adds no JSON fields. The overview counts the raw number of `events` of each kind, and dense markers can fall on the same pixel. Each kind has at most 10 detail plots, ordered by segment or event grade, then by severity descending and start ascending. For L+R the spectrogram takes the stronger of both channels per cell, and mix uses the left/right average waveform. Detail plot size, count and FFT frame count have fixed limits, while the overview still scans all samples and events. Plot timing tests exclude file decoding and detection.

## Review basis

Level measurements follow [ITU-R BS.1770-4 Annexes 1 and 2](https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.1770-4-201510-S%21%21PDF-E.pdf). True peak is the larger of the annex polyphase FIR and the raw sample peak; 88.2/96 kHz use phases 0 and 2 and other inputs use four phases. Interpolation is applied only where all 12 taps fall inside the file, and the sample peak is kept at both ends. Synthetic signal regression is grade A evidence; accuracy on real recordings still awaits user acceptance.

## Proximity and clipping links

proximity is a recording technique hint. Its value records bass_db (low to mid frequency energy ratio, null when it cannot be computed), pops_per_min, peak_fraction, linked_segments, support and triggered. support is the number of the first three items that meet their condition, and the hint triggers only when all three do. In clipping.segments, cause = plosive and plosive_indices (an array of zero-based indices into plosive.events) only mean that the intervals intersect after extending each end by 50 ms. This does not prove causation and does not override the clipping advice. A plosive event's own clipped flag still refers to the raw time overlap. Sibilance is low-confidence reference information only and never enters the tasks.
