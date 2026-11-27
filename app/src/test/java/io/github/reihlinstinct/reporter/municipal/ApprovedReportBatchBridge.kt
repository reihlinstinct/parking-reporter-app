package io.github.reihlinstinct.reporter.municipal

import java.io.File

/** Private stdio adapter for several general approved reports in ONE process and ONE login.
 * Each case keeps its own [ApprovedReportCiBridge]: same payload, photo and accepted-ID checks,
 * its own staged directory, its own case reference. Category numbers stay data (no catalog).
 * Cases run strictly in prepared order. A position is burned before contact, and any failure
 * poisons the whole batch: no retry, fallback, resume, skip or reordering.
 */
class ApprovedReportBatchBridge(client: MunicipalClient,
    private val contact: LinkedHashMap<String, Any?>, private val root: File) {
    private val shared = SharedLogin(client)
    private val reports = linkedMapOf<String, Map<String, Any?>>()
    private val bridges = linkedMapOf<String, ApprovedReportCiBridge>()
    private var loggedIn = false
    private var next = 0
    private var active: ApprovedReportCiBridge? = null
    private var poisoned = false

    private class SharedLogin(private val delegate: MunicipalClient) : MunicipalClient by delegate {
        private var token: String? = null
        override fun login(): String = token ?: delegate.login().also { token = it }
    }

    @Suppress("UNCHECKED_CAST")
    fun call(request: Map<String, Any?>): Map<String, Any?> {
        check(!poisoned)
        try {
            return when (request["operation"]) {
                "prepare" -> {
                    require(request.keys == setOf("operation", "report"))
                    check(!loggedIn && reports.size < 20)
                    val raw = request["report"] as Map<String, Any?>
                    val id = raw["reportId"] as String
                    require(Regex("[A-Za-z0-9_-]{1,80}").matches(id) && id !in reports)
                    val frozen = PythonJson.loads(PythonJson.dumps(raw)) as Map<String, Any?>
                    val directory = File(root, "reports/$id").canonicalFile
                    require(directory.toPath().startsWith(root.canonicalFile.toPath()))
                    val bridge = ApprovedReportCiBridge(shared, LinkedHashMap(contact), directory)
                    bridge.call(mapOf("operation" to "prepare", "report" to frozen))
                    reports[id] = frozen
                    bridges[id] = bridge
                    mapOf("success" to true)
                }
                "login" -> {
                    require(request.keys == setOf("operation"))
                    check(!loggedIn && reports.isNotEmpty())
                    bridges.values.forEach { it.call(mapOf("operation" to "login")) }
                    loggedIn = true
                    mapOf("success" to true)
                }
                "create" -> {
                    require(request.keys == setOf("operation", "report"))
                    check(loggedIn && active == null && next < reports.size)
                    val id = reports.keys.elementAt(next)
                    val submitted = PythonJson.loads(PythonJson.dumps(request["report"])) as Map<String, Any?>
                    require(PythonJson.dumps(submitted) == PythonJson.dumps(reports[id]!!))
                    val bridge = bridges.getValue(id)
                    active = bridge
                    next += 1 // Burn the position before contact/CreateCase.
                    bridge.call(request + ("report" to submitted))
                }
                "attach" -> {
                    require(request.keys == setOf("operation", "case", "photo"))
                    val bridge = checkNotNull(active)
                    val response = bridge.call(request)
                    if (bridge.photosRemaining() == 0) active = null
                    response
                }
                else -> error("unsupported batch operation")
            }
        } catch (failure: Throwable) {
            poisoned = true
            throw failure
        }
    }

    companion object {
        @JvmStatic fun main(args: Array<String>) {
            try {
                fun env(name: String) = System.getenv(name)?.takeIf { it.isNotBlank() }
                    ?: error("missing private configuration")
                require(args.isEmpty() && env("BATCH_CASES_AUTHORIZED") == "APPROVED_REPORTS_ONCE")
                val bridge = ApprovedReportBatchBridge(
                    OkHttpMunicipalClient(env("J106_SUBSCRIPTION_KEY"), env("J106_APP_USERNAME"),
                        env("J106_APP_PASSWORD"), diagnostic = { response ->
                            File(env("BATCH_PRIVATE_ROOT"), "response-private.jsonl").appendText(
                                PythonJson.dumps(linkedMapOf("endpoint" to response.endpoint,
                                    "status" to response.status, "failure" to response.failure)) + "\n")
                        }),
                    MunicipalPayloads.buildContact(MunicipalPayloads.Reporter(env("REPORTER_FIRST_NAME"),
                        env("REPORTER_LAST_NAME"), env("REPORTER_PHONE"), env("REPORTER_ID_NUMBER"),
                        env("REPORTER_EMAIL"))), File(env("BATCH_PRIVATE_ROOT")))
                val reader = System.`in`.bufferedReader()
                while (true) {
                    val line = StringBuilder()
                    while (true) {
                        val c = reader.read()
                        if (c == -1 || c == 10) break
                        require(line.length < 1_048_576)
                        line.append(c.toChar())
                    }
                    if (line.isEmpty()) break
                    try {
                        @Suppress("UNCHECKED_CAST")
                        val request = PythonJson.loads(line.toString()) as Map<String, Any?>
                        println(PythonJson.dumps(bridge.call(request)))
                        System.out.flush()
                    } catch (_: Throwable) {
                        println("{\"success\":false,\"error\":\"APPROVED_REPORT_BATCH_STOPPED_RECONCILE\"}")
                        System.out.flush()
                        return
                    }
                }
            } catch (_: Throwable) {
                println("{\"success\":false,\"error\":\"APPROVED_REPORT_BATCH_UNAVAILABLE\"}")
                System.out.flush()
            }
        }
    }
}
