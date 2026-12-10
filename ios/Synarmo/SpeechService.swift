import AVFoundation
import Combine

@MainActor
final class SpeechService: NSObject, ObservableObject {
    @Published private(set) var isSpeaking = false
    private let synthesizer = AVSpeechSynthesizer()
    private var lastSpokenText = ""
    private var speakBuffer = ""

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    func toggle(text: String, settings: ComposeSettings) {
        if isSpeaking || synthesizer.isSpeaking {
            synthesizer.stopSpeaking(at: .immediate)
            return
        }
        let currentText = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !currentText.isEmpty else { return }

        let textToSpeak = nextSpeakBuffer(for: currentText)
        guard !textToSpeak.isEmpty else { return }

        let utterance = AVSpeechUtterance(string: textToSpeak)
        utterance.rate = Float(settings.speechRate)
        utterance.pitchMultiplier = Float(settings.speechPitch)
        lastSpokenText = currentText
        isSpeaking = true
        synthesizer.speak(utterance)
    }

    func reset() {
        synthesizer.stopSpeaking(at: .immediate)
        lastSpokenText = ""
        speakBuffer = ""
        isSpeaking = false
    }

    private func nextSpeakBuffer(for currentText: String) -> String {
        if currentText == lastSpokenText, !speakBuffer.isEmpty {
            return speakBuffer
        }

        if currentText.hasPrefix(lastSpokenText) {
            let appendedText = String(currentText.dropFirst(lastSpokenText.count))
                .trimmingCharacters(in: .whitespacesAndNewlines)
            if !appendedText.isEmpty {
                speakBuffer = appendedText
                return appendedText
            }
        }

        // A deletion or an edit to existing text is a correction, so give it
        // full context instead of trying to infer which words changed.
        speakBuffer = currentText
        return currentText
    }
}

extension SpeechService: AVSpeechSynthesizerDelegate {
    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didStart utterance: AVSpeechUtterance) {
        Task { @MainActor in isSpeaking = true }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        Task { @MainActor in isSpeaking = false }
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) {
        Task { @MainActor in isSpeaking = false }
    }
}
