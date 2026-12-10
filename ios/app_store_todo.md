# iOS App Store readiness

This app is currently being developed and shared through GitHub. It is **not**
planned for App Store submission now, so a paid Apple Developer membership,
Support URL, and App Store metadata are deferred until a release decision.

## Completed

- [x] On-device inference: typed text and generated suggestions are not sent to a Synarmo server.
- [x] No analytics, advertising, account, cloud sync, microphone, contacts, photos, or location access in the iOS app.
- [x] Model URL pinned to Hugging Face revision `4d1423f9c6e3ed6b48b20b9bf9fcf8dee4f16cdb`.
- [x] GGUF file size and SHA-256 are verified before installation and before reuse.
- [x] Downloaded model is excluded from iCloud/iTunes backup.
- [x] Users can delete the model, saved contexts, settings, and all other app-local data.
- [x] Simple in-app privacy and open-source-license notices are available in Settings and the project README.

## Required before an App Store submission

- [ ] Publish a privacy policy and link to it in App Store Connect and inside the app.
- [ ] Confirm Hugging Face request-log/retention terms and make App Privacy answers match them exactly.
- [ ] Confirm rights to redistribute the selected QuantFactory GGUF and comply with the Llama 3.2 Community License.
- [ ] Include complete third-party notices and the applicable full license texts in the release artifact.
- [ ] Build, archive, sign, and validate the exact Release IPA with the final Apple distribution identity.
- [ ] Test on current iPhone and iPad hardware: download interruption, offline use, low storage, low memory, thermal/battery behavior, deletion, and accessibility.
- [ ] Create accurate store metadata, screenshots using fictional text, age rating, review notes, support contact, and privacy-policy URL.
- [ ] Add production hardening and test coverage for downloader failures, checksum rejection, native inference failures, and request-cancellation races.

## Current privacy statement

Typed text, suggestions, and saved contexts stay on the device. The app downloads
the selected on-device model from Hugging Face only after the user chooses to do
so. It has no analytics, advertising, accounts, or cloud synchronization.
