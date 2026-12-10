import Combine
import CryptoKit
import Foundation

@MainActor
final class ModelDownloadService: ObservableObject {
    enum State: Equatable {
        case notDownloaded
        case downloading(progress: Double)
        case downloaded(URL)
        case failed(String)
    }

    @Published private(set) var state: State = .notDownloaded

    var localModelURL: URL {
        get throws {
            let directory = try FileManager.default.url(
                for: .applicationSupportDirectory,
                in: .userDomainMask,
                appropriateFor: nil,
                create: true
            ).appendingPathComponent("Synarmo/Models", isDirectory: true)
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            return directory.appendingPathComponent(ModelConfiguration.filename)
        }
    }

    func restoreState() {
        guard let url = try? localModelURL else { return }
        guard FileManager.default.fileExists(atPath: url.path), isValidModel(at: url) else {
            try? FileManager.default.removeItem(at: url)
            state = .notDownloaded
            return
        }
        state = .downloaded(url)
    }

    func download() async throws -> URL {
        let destination = try localModelURL
        if FileManager.default.fileExists(atPath: destination.path) {
            if isValidModel(at: destination) {
                state = .downloaded(destination)
                return destination
            }
            try FileManager.default.removeItem(at: destination)
        }
        state = .downloading(progress: 0)
        do {
            let (temporaryURL, response) = try await URLSession.shared.download(from: ModelConfiguration.downloadURL)
            guard let httpResponse = response as? HTTPURLResponse,
                  (200..<300).contains(httpResponse.statusCode)
            else {
                throw URLError(.badServerResponse)
            }
            guard isValidModel(at: temporaryURL) else {
                throw URLError(.cannotDecodeContentData)
            }
            try? FileManager.default.removeItem(at: destination)
            try FileManager.default.moveItem(at: temporaryURL, to: destination)
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try destination.setResourceValues(values)
            state = .downloaded(destination)
            return destination
        } catch {
            state = .failed(error.localizedDescription)
            throw error
        }
    }

    func delete() throws {
        let destination = try localModelURL
        if FileManager.default.fileExists(atPath: destination.path) {
            try FileManager.default.removeItem(at: destination)
        }
        state = .notDownloaded
    }

    private func isValidModel(at url: URL) -> Bool {
        guard (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize).map(Int64.init) == ModelConfiguration.sizeBytes,
              let handle = try? FileHandle(forReadingFrom: url)
        else { return false }
        defer { try? handle.close() }

        var hasher = SHA256()
        while true {
            let chunk = (try? handle.read(upToCount: 1_048_576)) ?? Data()
            guard !chunk.isEmpty else { break }
            hasher.update(data: chunk)
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined() == ModelConfiguration.sha256
    }
}
