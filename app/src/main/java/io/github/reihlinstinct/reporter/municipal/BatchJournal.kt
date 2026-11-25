package io.github.reihlinstinct.reporter.municipal

import java.io.File
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Native multi-report submission: durable per-batch receipt journal.
 *
 * A batch is an explicit, ordered list of EXISTING ledger reports (one case
 * per report, never several reports in one case and never several photos in
 * one). This journal is the app's LOCAL receipt record: it mirrors outcomes
 * the per-report submission state files are authoritative for, so the batch
 * screen and later reconciliation see exactly what happened per report. It
 * is NOT the shared remote batch journal (the Python controller / encrypted
 * CAS lane) and is never a substitute for it: no cross-runner or cross-device
 * dedupe happens here, and nothing in this file is municipal case history -
 * the city-returned identifiers live in the per-report submission state files
 * this journal only mirrors. The remote transport the production send gate
 * needs is documented in docs/NATIVE_MULTI_REPORT.md.
 *
 * Durability rules mirror FileSubmissionStateStore:
 * - the intent to send a report is persisted (status "sending") BEFORE the
 *   first network call for it, and the outcome is persisted right after;
 * - writes are atomic (tmp + rename + fsync); a read of unreadable or
 *   wrongly shaped data throws, so a batch run refuses instead of guessing;
 * - an entry found as "sending" at load means the process died mid-attempt:
 *   it is shown as an unknown outcome and reconciled only through the
 *   fail-closed per-report state machine, never silently re-marked.
 */
class BatchReportReceipt(
    val stableId: String,
    var status: String,
    var caseNumber: String? = null,
    var reason: String? = null,
    var detail: String? = null,
    var updatedAtEpochMs: Long = 0,
) {
    fun copy(): BatchReportReceipt = BatchReportReceipt(stableId, status, caseNumber, reason, detail, updatedAtEpochMs)

    companion object {
        const val PENDING = "pending"
        const val SENDING = "sending"
        const val SENT = "sent"
        const val BLOCKED = "blocked"
        const val UNCERTAIN = "uncertain"
    }
}

class BatchJournal(
    val batchId: String,
    val createdAtEpochMs: Long,
    val reports: MutableList<BatchReportReceipt>,
    var status: String,
) {
    fun copy(): BatchJournal = BatchJournal(batchId, createdAtEpochMs, reports.map { it.copy() }.toMutableList(), status)

    fun receipt(stableId: String): BatchReportReceipt? = reports.firstOrNull { it.stableId == stableId }

    /**
     * True when a report's municipal outcome is unknown (uncertain, or left as
     * "sending" by a crash). Send-all must stay disabled and must not run
     * until a human reconciles it through the per-report state.
     */
    fun hasUnresolvedOutcome(): Boolean =
        reports.any { it.status == BatchReportReceipt.UNCERTAIN || it.status == BatchReportReceipt.SENDING }

    companion object {
        const val OPEN = "open"
        const val SENDING = "sending"
        const val STOPPED = "stopped"
        const val COMPLETE = "complete"
    }
}

class BatchJournalStore private constructor(private val file: File) {

    fun load(): BatchJournal? {
        if (!file.exists()) return null
        check(file.isFile) { "Batch journal path is not a file." }
        val parsed = PythonJson.loads(file.readText(Charsets.UTF_8))
        check(parsed is MutableMap<*, *>) { "Batch journal is not an object." }
        return decode(parsed as Map<String, Any?>)
    }

    /** Atomic persist (tmp + rename + fsync), same pattern as the per-report state store. */
    fun save(journal: BatchJournal) {
        val dir = file.parentFile ?: throw MunicipalInputException("Batch journal has no directory.")
        check(dir.mkdirs() || dir.isDirectory) { "Batch journal directory unavailable." }
        val tmp = File(dir, file.name + ".tmp")
        try {
            java.io.FileOutputStream(tmp).use { out ->
                out.write(PythonJson.writeBytes(encode(journal)))
                out.fd.sync()
            }
            check(tmp.renameTo(file)) { "Batch journal persist failed." }
            try {
                java.nio.channels.FileChannel.open(dir.toPath(), java.nio.file.StandardOpenOption.READ).use { it.force(true) }
            } catch (_: Exception) {
            }
        } finally {
            if (tmp.exists() && !tmp.delete()) tmp.deleteOnExit()
        }
    }

    /**
     * One running submission per batch, process-wide: a second run for the
     * same batch while one is in flight is refused, never raced.
     */
    fun <T> withRunLock(block: () -> T): T {
        val claim = LOCKS.computeIfAbsent(file.canonicalFile.absolutePath) { AtomicBoolean() }
        if (!claim.compareAndSet(false, true)) {
            throw MunicipalReviewNeededException("This batch already has a submission run in flight.")
        }
        try {
            return block()
        } finally {
            claim.set(false)
        }
    }

    companion object {
        private val LOCKS = ConcurrentHashMap<String, AtomicBoolean>()
        private val ID = Regex("[A-Za-z0-9\\-]+")

        /** Creates and persists a new batch over existing ledger reports, in the given order. */
        fun create(batchesDir: File, stableIds: List<String>, nowEpochMs: Long = System.currentTimeMillis()): BatchJournal {
            require(stableIds.isNotEmpty()) { "A batch needs at least one report." }
            require(stableIds.size == stableIds.toSet().size) { "A report can appear only once in a batch." }
            require(stableIds.all { ID.matches(it) }) { "Invalid report id." }
            val journal = BatchJournal(
                batchId = UUID.randomUUID().toString(),
                createdAtEpochMs = nowEpochMs,
                reports = stableIds.map { BatchReportReceipt(it, BatchReportReceipt.PENDING, updatedAtEpochMs = nowEpochMs) }.toMutableList(),
                status = BatchJournal.OPEN,
            )
            forBatch(batchesDir, journal.batchId).save(journal)
            return journal
        }

        /**
         * Cold-start discovery: the newest batch that is not COMPLETE, read
         * from the durable files (the in-memory batch id does not survive
         * process death). An unreadable file is never guessed at: it is
         * counted in [unreadable] so the caller can say so instead of
         * silently showing no batch.
         */
        class Discovery(val journal: BatchJournal?, val unreadable: Int)

        fun discoverIncomplete(batchesDir: File): Discovery {
            // No directory yet is a healthy "no batches". A path that exists but is not a
            // readable directory is an error, never an empty result.
            if (!batchesDir.exists()) return Discovery(null, 0)
            if (!batchesDir.isDirectory) return Discovery(null, 1)
            val files = batchesDir.listFiles { f -> f.isFile && f.name.endsWith(".json") } ?: return Discovery(null, 1)
            var unreadable = 0
            val open = files.mapNotNull { f ->
                val id = f.name.removeSuffix(".json")
                if (!ID.matches(id)) { unreadable++; return@mapNotNull null }
                try { forBatch(batchesDir, id).load() } catch (_: Exception) { unreadable++; null }
            }.filter { it.status != BatchJournal.COMPLETE }
            return Discovery(open.maxByOrNull { it.createdAtEpochMs }, unreadable)
        }

        fun forBatch(batchesDir: File, batchId: String): BatchJournalStore {
            require(ID.matches(batchId)) { "Invalid batch id." }
            return BatchJournalStore(File(batchesDir, "$batchId.json"))
        }

        private fun encode(journal: BatchJournal): Map<String, Any?> = linkedMapOf(
            "version" to 1,
            "batch_id" to journal.batchId,
            "created_at" to journal.createdAtEpochMs,
            "status" to journal.status,
            "reports" to journal.reports.map {
                linkedMapOf<String, Any?>(
                    "stable_id" to it.stableId,
                    "status" to it.status,
                    "case_number" to it.caseNumber,
                    "reason" to it.reason,
                    "detail" to it.detail,
                    "updated_at" to it.updatedAtEpochMs,
                )
            },
        )

        @Suppress("UNCHECKED_CAST")
        private fun decode(raw: Map<String, Any?>): BatchJournal {
            check((raw["version"] as? Number)?.toInt() == 1) { "Unknown batch journal version." }
            val batchId = raw["batch_id"] as? String ?: throw IllegalStateException("Batch journal lost its id.")
            val createdAt = (raw["created_at"] as? Number)?.toLong() ?: 0L
            val status = raw["status"] as? String ?: throw IllegalStateException("Batch journal lost its status.")
            check(status in setOf(BatchJournal.OPEN, BatchJournal.SENDING, BatchJournal.STOPPED, BatchJournal.COMPLETE)) {
                "Unknown batch status."
            }
            val rows = raw["reports"] as? List<*> ?: throw IllegalStateException("Batch journal lost its report list.")
            val reports = rows.map { row ->
                val map = row as? Map<String, Any?> ?: throw IllegalStateException("Batch journal row unreadable.")
                val stableId = map["stable_id"] as? String ?: throw IllegalStateException("Batch journal row lost its report id.")
                when (map["status"] as? String) {
                    BatchReportReceipt.PENDING, BatchReportReceipt.SENDING, BatchReportReceipt.SENT,
                    BatchReportReceipt.BLOCKED, BatchReportReceipt.UNCERTAIN -> Unit
                    else -> throw IllegalStateException("Unknown per-report batch status.")
                }
                BatchReportReceipt(
                    stableId = stableId,
                    status = map["status"] as String,
                    caseNumber = map["case_number"] as? String,
                    reason = map["reason"] as? String,
                    detail = map["detail"] as? String,
                    updatedAtEpochMs = (map["updated_at"] as? Number)?.toLong() ?: 0L,
                )
            }.toMutableList()
            check(reports.isNotEmpty()) { "Batch journal has no reports." }
            return BatchJournal(batchId, createdAt, reports, status)
        }
    }
}
