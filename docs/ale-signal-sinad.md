# ALE signal SINAD

MIL-STD-188-141B (1 March 1999), Appendix A §A.5.4.1.2, requires
`(S+N+D)/(N+D)` averaged over the duration of each received ALE signal and
applies the measurement to all ALE signals. A signal here is one contiguous
transmitted frame or sound. A handshake can contain several such transmissions.
Under §§A.5.2.5 and A.5.2.5.1 and Figure A-14, a call starts with the first word
of the calling cycle, includes any message, and ends after the complete
conclusion. Under §§A.5.2.3.2.2, A.5.2.3.2.3 and A.5.2.5.3, the conclusion
starts with TIS or TWAS and includes any alternating DATA and REP words of
the transmitting address. A sound or protocol exception can start with TIS
or TWAS. A scanning sound includes repeats of the whole address through
the end of that transmission (§A.5.3.3, Figures A-22 and A-24).
Section A.5.5.2.4 describes end-of-frame detection by examining subsequent
redundant word phases for the end of a valid conclusion, including the
last-word wait. Section A.5.2.5.1 explicitly allows receivers to acquire midway
through a signal because there is no special start-of-frame word.

The receiver estimates boundaries using the selected demodulator word windows
and captured low-level audio. A start requires at least 100 ms of low-level
audio next to the first TO, THRU, TIS, or TWAS window. Subsequent windows must
be contiguous within half a symbol. The last conclusion word must be followed
by at least 100 ms of low-level audio. Edge matching allows half a symbol of
timing error. Reported sample loss invalidates the measurement in the receiving stream. These thresholds
are receiver choices. Section A.5.4.1.2 supplies the duration and ratio but
does not specify thresholds, a tone estimator, or how to infer an unseen edge.

The decoder sums AC energy and residual energy across all samples of the
selected symbol windows. The residual subtracts the detected ALE tone
energy. Dividing the two energy sums is equivalent to dividing the
duration-averaged powers. The receiver converts to dB as in §A.5.4.1.4 and
rounds and clamps to the 0–30 display scale in §A.4.1.5. Section A.5.4.2.2
specifies the 1 dB steps and assigns 0 to 0 dB or below and 31 to no measurement.

The existing word records carry `signal_sinad_score` (integer) and
`signal_sinad_valid` (boolean). Only the last word of a measured signal
carries a valid score. Other words, older recordings without the fields, and
unavailable measurements carry score 31 and validity false. The original
`sinad` field still carries the legacy per-word estimate.

The quiet-edge detector and word tracker limit coverage. In particular,
background audio can hide edges, a fade can look like a gap, and scanning or
a recording can expose only part of a signal. Frames containing undecodable
windows or data blocks that the word decoder cannot track may have no score.
The implementation does not establish full coverage of all Appendix A
signals, including optional protocols with other framing.
