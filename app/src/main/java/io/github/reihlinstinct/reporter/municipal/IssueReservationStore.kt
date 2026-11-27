package io.github.reihlinstinct.reporter.municipal

import java.io.File
import java.io.RandomAccessFile
import java.nio.charset.StandardCharsets

/** Additive durable issue holds. Does not rewrite legacy report receipts or release uncertain effects.
 * One process-wide + OS file lock protects create-only identity reservations across instances.
 * No network, retries, reset, delete, overwrite or resume operation exists here.
 */
class IssueReservationStore internal constructor(
    private val root: File,
    private val syncDirectory: (File) -> Unit,
) {
    constructor(root: File) : this(root, ::forceDirectory)

    data class Hold(val identity: String, val reportId: String, val manifestSha256: String)
    sealed interface Result {
        data class Reserved(val hold: Hold) : Result
        data class Held(val hold: Hold) : Result
    }
    /** Read-only legacy seeding uses the same create-only path, never a different reset operation.
     * A caller must resolve all old report/secondary-photo records and municipal state first.
     * This function is deliberately not an automatic migration or authority source.
     */
    fun reserve(identity: String, reportId: String, manifestSha256: String): Result = synchronized(monitor) {
        require(hash.matches(identity) && hash.matches(manifestSha256))
        require(Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,119}").matches(reportId))
        require(!java.nio.file.Files.isSymbolicLink(root.toPath()))
        // The adapter supplies an existing app-private parent. Do not recursively create an
        // unsynced ancestor chain. Sync even an existing root's parent on retry after failure.
        val parent = root.absoluteFile.parentFile ?: error("issue store parent unavailable")
        require(parent.isDirectory && !java.nio.file.Files.isSymbolicLink(parent.toPath()))
        check(root.isDirectory || root.mkdir() || root.isDirectory)
        syncDirectory(parent)
        val lockFile = File(root, ".lock")
        require(!java.nio.file.Files.isSymbolicLink(lockFile.toPath()))
        RandomAccessFile(lockFile, "rw").use { lock -> lock.channel.lock().use {
            val target = File(root, "$identity.hold")
            require(!java.nio.file.Files.isSymbolicLink(target.toPath()))
            if (target.exists()) {
                // Retry must complete the persistence barrier that a previous call may have
                // failed after CREATE_NEW. Never acknowledge a hold before this succeeds.
                syncDirectory(root)
                return@synchronized Result.Held(read(target, identity))
            }
            val hold = Hold(identity, reportId, manifestSha256)
            // CREATE_NEW is authoritative. A partial file after write/ack loss holds; it is never
            // automatically removed, even if decode fails on the next call.
            java.nio.channels.FileChannel.open(target.toPath(), java.nio.file.StandardOpenOption.CREATE_NEW,
                java.nio.file.StandardOpenOption.WRITE).use { channel ->
                val data = "$identity\n$reportId\n$manifestSha256\n".toByteArray(StandardCharsets.UTF_8)
                val buffer = java.nio.ByteBuffer.wrap(data)
                while (buffer.hasRemaining()) channel.write(buffer)
                channel.force(true)
            }
            // Directory sync is part of acknowledged persistence. Failure leaves the hold in place.
            syncDirectory(root)
            Result.Reserved(hold)
        } }
    }
    private fun read(file: File, identity: String): Hold {
        check(file.isFile && file.length() in 1..1024) { "issue hold unavailable; reconcile" }
        val fields = file.readText(StandardCharsets.UTF_8).split('\n')
        check(fields.size == 4 && fields.last().isEmpty() && fields[0] == identity &&
            Regex("[A-Za-z0-9][A-Za-z0-9_-]{0,119}").matches(fields[1]) && hash.matches(fields[2])) {
            "issue hold unavailable; reconcile"
        }
        return Hold(fields[0], fields[1], fields[2])
    }
    companion object {
        private fun forceDirectory(directory: File) {
            java.nio.channels.FileChannel.open(directory.toPath(), java.nio.file.StandardOpenOption.READ).use { it.force(true) }
        }
        private val monitor = Any()
        private val hash = Regex("[a-f0-9]{64}")
    }
}
