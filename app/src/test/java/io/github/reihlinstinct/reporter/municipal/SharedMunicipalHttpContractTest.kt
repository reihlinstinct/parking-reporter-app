package io.github.reihlinstinct.reporter.municipal

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.Closeable
import java.io.File
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URI
import java.nio.file.Files
import java.util.concurrent.TimeUnit

/** Actual OkHttp transport to the same Python HTTP server used by iOS and the reader.
 * No MockWebServer, URL interception, real credentials, city hosts or VPN.
 */
class SharedMunicipalHttpContractTest {
    private fun client(server: SharedPythonMunicipalServer) = OkHttpMunicipalClient.forTesting(
        server.baseUrl, "synthetic-key", "synthetic-user", "synthetic-password",
    )

    @Test fun realHttpHappyPathAndCatalogReachTheSharedServer() {
        SharedPythonMunicipalServer.start().use { server ->
            val api = client(server)
            val token = api.login()
            assertEquals("mock-token-1", token)
            val contact = linkedMapOf<String, Any?>("Email" to "synthetic@example.invalid")
            val updated = api.upsertContact(token, contact)
            contact["ContactIdInCRM"] = updated["ContactIdInCRM"]
            val created = api.createCase(token, contact, linkedMapOf("description" to "synthetic test"))
            assertEquals("mock-case-1", created["CaseIdInCRM"])
            assertEquals("mock-web-1", created["WebCaseIdInCRM"])
            assertEquals("0000-0000001", created["CaseNumberInCRM"])
            api.attachPhoto(token, "mock-case-1", "mock-web-1", "synthetic.jpg", byteArrayOf(1, 2, 3))
            assertEquals(listOf("900001", "900002"), api.subjectCategories(token).map { it.code })
            val counts = server.counts()
            assertEquals(5, counts.length())
            for (endpoint in listOf("Login", "createupdatecontact", "CreateCase", "AddFileToCase", "GetSubjectCategories")) {
                assertEquals(endpoint, 1, counts.getInt(endpoint))
            }
            assertFalse(counts.has("GetContactCases"))
        }
    }

    @Test fun documentedQueuedCaseVariantPreservesZeroCrmWebPairWithoutInventingANumber() {
        SharedPythonMunicipalServer.start().use { server ->
            server.failNext("queued_case", "CreateCase")
            val api = client(server)
            val token = api.login()
            val receipt = api.createCase(token, linkedMapOf(), linkedMapOf())
            val crm = receipt["CaseIdInCRM"] as String
            val web = receipt["WebCaseIdInCRM"] as String
            assertEquals("00000000-0000-0000-0000-000000000000", crm)
            assertEquals("mock-web-1", web)
            assertFalse(receipt.containsKey("CaseNumberInCRM"))
            assertThrows(MunicipalApiException::class.java) {
                api.attachPhoto(token, web, web, "synthetic.jpg", byteArrayOf(1))
            }
            // The simulator checks the returned pair in this mode. This only
            // succeeds if the real client serializes zero CRM and web separately.
            api.attachPhoto(token, crm, web, "synthetic.jpg", byteArrayOf(1))
            assertEquals(1, server.counts().getInt("CreateCase"))
            assertEquals(2, server.counts().getInt("AddFileToCase"))
        }
    }

    @Test fun invalidResponsesAreRejectedOnceAtEveryPostBoundary() {
        SharedPythonMunicipalServer.start().use { server ->
            val modes = listOf("bad_success", "missing_success", "failure", "bad_json", "non_object",
                "unauthorized", "rate_limit", "server_error", "redirect", "drop", "oversized")
            for (endpoint in listOf("Login", "createupdatecontact", "CreateCase", "AddFileToCase")) {
                for (mode in modes) {
                    server.reset()
                    server.failNext(mode, endpoint)
                    val api = client(server)
                    val error = assertThrows("$endpoint/$mode", MunicipalApiException::class.java) {
                        when (endpoint) {
                            "Login" -> api.login()
                            "createupdatecontact" -> api.upsertContact("mock-token", linkedMapOf())
                            "CreateCase" -> api.createCase("mock-token", linkedMapOf(), linkedMapOf())
                            else -> api.attachPhoto("mock-token", "mock-case", "mock-web", "synthetic.jpg", byteArrayOf(1))
                        }
                    }
                    // count=1 falls back to success. A transparent retry would either
                    // succeed unexpectedly or make this exact request count fail.
                    val counts = server.counts()
                    assertEquals("$endpoint/$mode", 1, counts.getInt(endpoint))
                    assertEquals("$endpoint/$mode", 1, counts.length())
                    assertFalse(error.message.orEmpty().contains("synthetic-password"))
                    assertFalse(error.message.orEmpty().contains("mock-token"))
                    assertFalse(error.message.orEmpty().contains(server.baseUrl.toString()))
                }
            }
        }
    }

    @Test fun aSuccessfulLoginWithoutATokenIsRefused() {
        SharedPythonMunicipalServer.start().use { server ->
            server.failNext("missing_token", "Login")
            assertThrows(MunicipalApiException::class.java) { client(server).login() }
            assertEquals(1, server.counts().getInt("Login"))
        }
    }

    @Test fun catalogRefusesInvalidBodiesHttpErrorsAndRedirectsWithoutRetry() {
        SharedPythonMunicipalServer.start().use { server ->
            for (mode in listOf("bad_json", "non_object", "bad_success", "failure", "missing_success",
                    "unauthorized", "rate_limit", "server_error", "redirect", "drop", "oversized")) {
                server.reset()
                server.failNext(mode, "GetSubjectCategories")
                assertThrows(mode, MunicipalApiException::class.java) {
                    client(server).subjectCategories("mock-token")
                }
                assertEquals(mode, 1, server.counts().getInt("GetSubjectCategories"))
                assertEquals(mode, 1, server.counts().length())
            }
        }
    }

    @Test fun droppedResponseAfterSuccessfulConnectionDoesNotRetryTheWrite() {
        SharedPythonMunicipalServer.start().use { server ->
            val api = client(server)
            val token = api.login() // warm the actual pooled HTTP/1.1 connection
            server.failNext("drop", "createupdatecontact")
            assertThrows(MunicipalApiException::class.java) { api.upsertContact(token, linkedMapOf()) }
            assertEquals(1, server.counts().getInt("Login"))
            assertEquals(1, server.counts().getInt("createupdatecontact"))
        }
    }

    @Test fun onlyAnExplicitCallerRequestConsumesTheRecoveryResponse() {
        SharedPythonMunicipalServer.start().use { server ->
            val api = client(server)
            server.failNext("rate_limit", "CreateCase")
            assertThrows(MunicipalApiException::class.java) {
                api.createCase("mock-token", linkedMapOf(), linkedMapOf())
            }
            assertEquals(1, server.counts().getInt("CreateCase"))
            val created = api.createCase("mock-token", linkedMapOf(), linkedMapOf())
            assertEquals("mock-case-1", created["CaseIdInCRM"])
            assertEquals(2, server.counts().getInt("CreateCase"))
        }
    }
}

/** Per-test child process, ephemeral loopback port, bounded startup and teardown.
 * The readiness file contains only the synthetic listener address. It is not
 * a response fixture: every assertion above crosses the real HTTP boundary.
 */
internal class SharedPythonMunicipalServer private constructor(
    private val process: Process,
    private val directory: File,
    val baseUrl: HttpUrl,
    private val controlUrl: String,
) : Closeable {
    private fun control(path: String, body: JSONObject? = null): JSONObject {
        val connection = URI.create("$controlUrl/__mock/$path").toURL()
            .openConnection(Proxy.NO_PROXY) as HttpURLConnection
        try {
            connection.connectTimeout = 2_000
            connection.readTimeout = 2_000
            connection.instanceFollowRedirects = false
            if (body != null) {
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            check(connection.responseCode == 200) { "Shared mock control failed" }
            return connection.inputStream.bufferedReader().use { JSONObject(it.readText()) }
        } finally {
            connection.disconnect()
        }
    }

    fun counts(): JSONObject = control("stats").getJSONObject("requests")
    fun reset() { control("reset", JSONObject()) }
    fun failNext(mode: String, endpoint: String) {
        control("scenario", JSONObject().put("mode", mode).put("endpoint", endpoint).put("count", 1))
    }

    override fun close() {
        try {
            stop(process)
        } finally {
            directory.deleteRecursively()
        }
    }

    companion object {
        private fun stop(process: Process) {
            process.destroy()
            if (!process.waitFor(3, TimeUnit.SECONDS)) {
                process.destroyForcibly()
                check(process.waitFor(3, TimeUnit.SECONDS)) { "Shared mock did not stop" }
            }
        }

        fun start(): SharedPythonMunicipalServer {
            val script = File(requireNotNull(System.getProperty("municipal.mock.server")) {
                "Gradle must supply the shared municipal server source path"
            }).canonicalFile
            check(script.isFile) { "Shared municipal server source missing" }
            val directory = Files.createTempDirectory("municipal-http-").toFile()
            val ready = File(directory, "ready.json")
            val process = try {
                ProcessBuilder("python3", script.path, "--port", "0", "--ready-file", ready.path)
                    .redirectErrorStream(true).redirectOutput(File(directory, "server.log")).start()
            } catch (failure: Throwable) {
                directory.deleteRecursively()
                throw failure
            }
            try {
                val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10)
                while (!ready.exists() && process.isAlive && System.nanoTime() < deadline) Thread.sleep(10)
                check(ready.isFile && process.isAlive) { "Shared municipal mock did not become ready" }
                val addresses = JSONObject(ready.readText())
                val baseUrl = addresses.getString("base_url").toHttpUrl()
                val controlUrl = addresses.getString("control_url").toHttpUrl()
                check(baseUrl.scheme == "http" && baseUrl.host == "127.0.0.1")
                check(controlUrl.scheme == "http" && controlUrl.host == "127.0.0.1" && controlUrl.port == baseUrl.port)
                val server = SharedPythonMunicipalServer(process, directory, baseUrl, controlUrl.toString().trimEnd('/'))
                server.counts() // readiness includes a real successful request, not only a file
                return server
            } catch (failure: Throwable) {
                try { stop(process) } finally { directory.deleteRecursively() }
                throw failure
            }
        }
    }
}
