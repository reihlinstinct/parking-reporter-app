package io.github.reihlinstinct.reporter.municipal

import java.io.File
import java.security.MessageDigest

/** Attachment only. No contact/case creation or automatic replay vocabulary. */
class ApprovedPhotoAppendBridge(private val client: MunicipalClient, private val root: File, private val bounded: Boolean = false) {
    private var token: String? = null
    private var poisoned = false
    private val attempted = mutableSetOf<String>()
    @Suppress("UNCHECKED_CAST")
    fun call(request: Map<String, Any?>): Map<String, Any?> {
        check(!poisoned)
        try {
            when (request["operation"]) {
                "login" -> {
                    require(request.keys == setOf("operation") && token == null)
                    token = client.login()
                }
                "attach" -> {
                    require(request.keys == setOf("operation", "case", "photo"))
                    val case = request["case"] as Map<String, Any?>
                    val photo = request["photo"] as Map<String, Any?>
                    val crm = case["CaseIdInCRM"] as String
                    val web = case["WebCaseIdInCRM"] as String
                    require(Regex("[0-9a-f-]{36}").matches(crm) && Regex("[0-9a-f-]{36}").matches(web))
                    val path = photo["path"] as String
                    require(Regex(if (bounded) "photos/(?:[1-9]|1[0-9]|20)\\.jpg" else "photos/[1-4]\\.jpg").matches(path))
                    require(attempted.add(path) && attempted.size <= (if (bounded) 20 else 4))
                    val file = File(root, path).canonicalFile
                    require(file.toPath().startsWith(root.canonicalFile.toPath()) && file.length() in 1..10_485_760)
                    val data = file.readBytes()
                    val sha = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }
                    require(sha == photo["sha256"] && data.size >= 3 && data[0] == 0xff.toByte() && data[1] == 0xd8.toByte())
                    client.attachPhoto(checkNotNull(token), crm, web, "late-${photo["sha256"]}.jpg", data)
                }
                else -> error("unsupported append operation")
            }
            return mapOf("success" to true)
        } catch (failure: Throwable) { poisoned = true; throw failure }
    }
    companion object {
        @JvmStatic fun main(args: Array<String>) {
            try {
                fun env(name: String) = System.getenv(name)?.takeIf { it.isNotBlank() } ?: error("configuration")
                val mode = env("PHOTO_APPEND_AUTHORIZED")
                require(args.isEmpty() && mode in setOf("APPEND_APPROVED_PHOTOS_ONCE", "APPEND_TWENTY_MORE_ONCE"))
                val root = File(env("BATCH_PRIVATE_ROOT"))
                val bridge = ApprovedPhotoAppendBridge(OkHttpMunicipalClient(env("J106_SUBSCRIPTION_KEY"), env("J106_APP_USERNAME"), env("J106_APP_PASSWORD"), diagnostic = { response ->
                    File(root, "response-private.jsonl").appendText(PythonJson.dumps(mapOf("endpoint" to response.endpoint, "status" to response.status, "failure" to response.failure)) + "\n")
                }), root, mode == "APPEND_TWENTY_MORE_ONCE")
                val reader = System.`in`.bufferedReader()
                while (true) {
                    val line = StringBuilder()
                    while (true) { val c = reader.read(); if (c == -1 || c == 10) break; require(line.length < 65536); line.append(c.toChar()) }
                    if (line.isEmpty()) break
                    try {
                        @Suppress("UNCHECKED_CAST")
                        val request = PythonJson.loads(line.toString()) as Map<String, Any?>
                        println(PythonJson.dumps(bridge.call(request))); System.out.flush()
                    } catch (_: Throwable) { println("{\"success\":false,\"error\":\"APPEND_STOPPED_RECONCILE\"}"); System.out.flush(); return }
                }
            } catch (_: Throwable) { println("{\"success\":false,\"error\":\"APPEND_UNAVAILABLE\"}"); System.out.flush() }
        }
    }
}
