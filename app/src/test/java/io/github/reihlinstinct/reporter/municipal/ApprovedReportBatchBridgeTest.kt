package io.github.reihlinstinct.reporter.municipal

import java.io.File
import java.nio.file.Files
import org.junit.Assert.*
import org.junit.Test

class ApprovedReportBatchBridgeTest {
    private class Client(var refuseCreateAt: Int = 0, var refusePhotoAt: Int = 0) : MunicipalClient {
        val calls = mutableListOf<String>()
        val payloads = mutableListOf<Map<String, Any?>>()
        private var attaches = 0
        override fun login(): String { calls += "login"; return "synthetic-token" }
        override fun subjectCategories(token: String): List<io.github.reihlinstinct.reporter.core.MunicipalSubject> =
            error("A catalog fetch is not a known-category submission prerequisite")
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls += "contact"; return mapOf("ContactIdInCRM" to "synthetic-contact")
        }
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> {
            calls += "create:${report["CaseSubjectCode"]}"; payloads += report.toMap()
            check(payloads.size != refuseCreateAt)
            val n = payloads.size
            return mapOf("CaseIdInCRM" to "00000000-0000-0000-0000-00000000000$n", "WebCaseIdInCRM" to "web$n", "CaseNumberInCRM" to null)
        }
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) {
            attaches += 1
            calls += "attach:$webCaseIdInCRM:$fileName"; check(attaches != refusePhotoAt)
        }
    }

    private fun report(root: File, id: String, code: String, count: Int, seed: Int): Map<String, Any?> {
        val photos = (1..count).map { index ->
            val file = File(root, "reports/$id/photos/approved-$index.jpg"); file.parentFile.mkdirs()
            val image = java.awt.image.BufferedImage(12, 12, java.awt.image.BufferedImage.TYPE_INT_RGB)
            val graphics = image.createGraphics()
            graphics.color = java.awt.Color(((index + seed * 7) * 400001) and 0xFFFFFF)
            graphics.fillRect(0, 0, 12, 12); graphics.dispose()
            javax.imageio.ImageIO.write(image, "jpg", file); image.flush()
            val hash = java.security.MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString("") { "%02x".format(it) }
            mapOf("path" to "photos/approved-$index.jpg", "sha256" to hash)
        }
        return mapOf("reportId" to id, "text" to "Synthetic wording $id.", "subjectCode" to code,
            "streetCode" to "", "streetName" to "", "houseNumber" to "", "locationDescription" to "Synthetic place $id",
            "coordinateX" to 220000, "coordinateY" to 630000, "photos" to photos)
    }

    private fun prepared(root: File, client: Client): Pair<ApprovedReportBatchBridge, List<Map<String, Any?>>> {
        val reports = listOf(report(root, "caseA", "1280", 2, 1), report(root, "caseB", "1072", 1, 2),
            report(root, "caseC", "5164", 3, 3))
        val bridge = ApprovedReportBatchBridge(client, linkedMapOf(), root)
        reports.forEach { bridge.call(mapOf("operation" to "prepare", "report" to it)) }
        bridge.call(mapOf("operation" to "login"))
        return bridge to reports
    }

    @Suppress("UNCHECKED_CAST")
    private fun fileAll(bridge: ApprovedReportBatchBridge, reports: List<Map<String, Any?>>) {
        for (report in reports) {
            val case = bridge.call(mapOf("operation" to "create", "report" to report))["case"]
            (report["photos"] as List<Map<String, Any?>>).forEach {
                bridge.call(mapOf("operation" to "attach", "case" to case, "photo" to it))
            }
        }
    }

    @Test fun mixedCategoriesAndPhotoCountsFileSequentiallyWithOneLoginAndOwnReferences() {
        val root = Files.createTempDirectory("batch-general").toFile()
        try {
            val client = Client(); val (bridge, reports) = prepared(root, client)
            fileAll(bridge, reports)
            assertEquals(1, client.calls.count { it == "login" })
            assertEquals(listOf("create:1280", "create:1072", "create:5164"), client.calls.filter { it.startsWith("create") })
            assertEquals(listOf("attach:web1:evidence-1.jpg", "attach:web1:evidence-2.jpg", "attach:web2:evidence-1.jpg",
                "attach:web3:evidence-1.jpg", "attach:web3:evidence-2.jpg", "attach:web3:evidence-3.jpg"),
                client.calls.filter { it.startsWith("attach") })
            assertEquals(listOf("Synthetic wording caseA.", "Synthetic wording caseB.", "Synthetic wording caseC."),
                client.payloads.map { it["CaseDescription"] })
        } finally { root.deleteRecursively() }
    }

    @Test fun createFailurePoisonsBatchWithoutContactingLaterCases() {
        val root = Files.createTempDirectory("batch-fail-create").toFile()
        try {
            val client = Client(refuseCreateAt = 2); val (bridge, reports) = prepared(root, client)
            assertThrows(IllegalStateException::class.java) { fileAll(bridge, reports) }
            assertEquals(2, client.calls.count { it.startsWith("create") })
            assertThrows(IllegalStateException::class.java) { bridge.call(mapOf("operation" to "create", "report" to reports[2])) }
            assertEquals(2, client.calls.count { it.startsWith("create") })
        } finally { root.deleteRecursively() }
    }

    @Test fun attachFailureBlocksRetryAndNextCase() {
        val root = Files.createTempDirectory("batch-fail-attach").toFile()
        try {
            val client = Client(refusePhotoAt = 2); val (bridge, reports) = prepared(root, client)
            assertThrows(IllegalStateException::class.java) { fileAll(bridge, reports) }
            assertEquals(1, client.calls.count { it.startsWith("create") })
            assertEquals(2, client.calls.count { it.startsWith("attach") })
        } finally { root.deleteRecursively() }
    }

    @Test fun skippingAPhotoOrReorderingCasesIsRefused() {
        val root = Files.createTempDirectory("batch-order").toFile()
        try {
            val client = Client(); val (bridge, reports) = prepared(root, client)
            assertThrows(RuntimeException::class.java) { bridge.call(mapOf("operation" to "create", "report" to reports[1])) }
            assertTrue(client.calls.none { it.startsWith("create") })
        } finally { root.deleteRecursively() }
        val root2 = Files.createTempDirectory("batch-skip").toFile()
        try {
            val client = Client(); val (bridge, reports) = prepared(root2, client)
            val case = bridge.call(mapOf("operation" to "create", "report" to reports[0]))["case"]
            @Suppress("UNCHECKED_CAST") val photos = reports[0]["photos"] as List<Map<String, Any?>>
            bridge.call(mapOf("operation" to "attach", "case" to case, "photo" to photos[0]))
            assertThrows(IllegalStateException::class.java) { bridge.call(mapOf("operation" to "create", "report" to reports[1])) }
        } finally { root2.deleteRecursively() }
    }

    @Test fun duplicateOrUnsafeIdentityRefusesBeforeLogin() {
        val root = Files.createTempDirectory("batch-ids").toFile()
        try {
            val bridge = ApprovedReportBatchBridge(Client(), linkedMapOf(), root)
            val one = report(root, "same", "1280", 1, 1)
            bridge.call(mapOf("operation" to "prepare", "report" to one))
            assertThrows(IllegalArgumentException::class.java) { bridge.call(mapOf("operation" to "prepare", "report" to one)) }
        } finally { root.deleteRecursively() }
    }
}
