package io.github.reihlinstinct.reporter.municipal

import java.nio.file.Files
import java.security.MessageDigest
import org.junit.Assert.*
import org.junit.Test

class ApprovedPhotoAppendBridgeTest {
    private class Fake : MunicipalClient {
        val calls = mutableListOf<String>()
        override fun login(): String { calls += "login"; return "synthetic" }
        override fun upsertContact(token: String, contact: LinkedHashMap<String, Any?>): Map<String, Any?> = error("no contact")
        override fun createCase(token: String, contact: LinkedHashMap<String, Any?>, report: LinkedHashMap<String, Any?>): Map<String, Any?> = error("no create")
        override fun attachPhoto(token: String, caseIdInCRM: String, webCaseIdInCRM: String, fileName: String, jpeg: ByteArray) { calls += "attach" }
    }
    @Test fun lateAttachmentOnly() {
        val root = Files.createTempDirectory("append-synthetic").toFile()
        try {
            val data = byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte(), 1)
            val file = java.io.File(root, "photos/1.jpg"); file.parentFile.mkdirs(); file.writeBytes(data)
            val sha = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }
            val client = Fake(); val bridge = ApprovedPhotoAppendBridge(client, root)
            bridge.call(mapOf("operation" to "login"))
            bridge.call(mapOf("operation" to "attach", "case" to mapOf("CaseIdInCRM" to "00000000-0000-0000-0000-000000000000", "WebCaseIdInCRM" to "11111111-1111-1111-1111-111111111111"), "photo" to mapOf("path" to "photos/1.jpg", "sha256" to sha)))
            assertEquals(listOf("login", "attach"), client.calls)
        } finally { root.deleteRecursively() }
    }
    @Test fun twentyAdditionalBoundAndNoReplay() {
        val root = Files.createTempDirectory("append-twenty-synthetic").toFile()
        try {
            val data = byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte(), 1)
            val sha = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }
            val client = Fake(); val bridge = ApprovedPhotoAppendBridge(client, root, true)
            bridge.call(mapOf("operation" to "login"))
            fun request(n: Int) = mapOf("operation" to "attach", "case" to mapOf("CaseIdInCRM" to "00000000-0000-0000-0000-000000000000", "WebCaseIdInCRM" to "11111111-1111-1111-1111-111111111111"), "photo" to mapOf("path" to "photos/$n.jpg", "sha256" to sha))
            for (n in 1..20) {
                val file = java.io.File(root, "photos/$n.jpg"); file.parentFile.mkdirs(); file.writeBytes(data)
                bridge.call(request(n))
            }
            assertEquals(20, client.calls.count { it == "attach" })
            assertThrows(Throwable::class.java) { bridge.call(request(20)) }
            assertEquals(20, client.calls.count { it == "attach" })
        } finally { root.deleteRecursively() }
    }
    @Test fun creationPermanentlyPoisons() {
        val root = Files.createTempDirectory("append-synthetic").toFile()
        try {
            val client=Fake(); val bridge=ApprovedPhotoAppendBridge(client,root)
            assertThrows(Throwable::class.java) { bridge.call(mapOf("operation" to "create")) }
            assertThrows(Throwable::class.java) { bridge.call(mapOf("operation" to "login")) }
            assertTrue(client.calls.isEmpty())
        } finally { root.deleteRecursively() }
    }
}
