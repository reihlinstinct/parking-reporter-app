package io.github.reihlinstinct.reporter.municipal

import io.github.reihlinstinct.reporter.core.PlateClass
import io.github.reihlinstinct.reporter.core.PlateClasses
import java.io.File
import java.security.MessageDigest

/** Private stdio transport for one approved data package. Category numbers are never an allowlist. */
class ApprovedReportCiBridge(
    private val client: MunicipalClient,
    private val reporter: LinkedHashMap<String, Any?>,
    private val root: File,
) {
    private var prepared: Map<String, Any?>? = null
    private var token: String? = null
    private var createAttempted = false
    private var reference: Map<String, Any?>? = null
    private val attemptedPhotos = mutableSetOf<String>()

    @Suppress("UNCHECKED_CAST")
    fun call(request: Map<String, Any?>): Map<String, Any?> = when (request["operation"]) {
        "prepare" -> {
            check(prepared == null && token == null && !createAttempted)
            val report = request["report"] as Map<String, Any?>
            payload(report)
            val photos = report["photos"] as List<Map<String, Any?>>
            require(photos.isNotEmpty())
            require(photos.map { it["sha256"] }.distinct().size == photos.size)
            photos.forEachIndexed { index, item -> photo(item, index) }
            prepared = PythonJson.loads(PythonJson.dumps(report)) as Map<String, Any?>
            mapOf("success" to true)
        }
        "login" -> {
            check(prepared != null && token == null && !createAttempted)
            // A grounded known category number is sufficient. Server refusals remain failures,
            // never a reason to rewrite the approved category or try another one.
            token = client.login()
            mapOf("success" to true)
        }
        "create" -> {
            check(prepared != null && token != null && !createAttempted)
            val report = request["report"] as Map<String, Any?>
            require(PythonJson.dumps(report) == PythonJson.dumps(prepared!!))
            val body = payload(report)
            createAttempted = true
            val contact = LinkedHashMap(reporter).apply { put("Token", token) }
            val registered = client.upsertContact(token!!, contact)
            val contactId = registered["ContactIdInCRM"] as? String
            require(!contactId.isNullOrBlank())
            contact["ContactIdInCRM"] = contactId
            val result = client.createCase(token!!, contact, body)
            val returned = linkedMapOf<String, Any?>(
                "CaseIdInCRM" to result["CaseIdInCRM"],
                "WebCaseIdInCRM" to result["WebCaseIdInCRM"],
                "CaseNumberInCRM" to result["CaseNumberInCRM"])
            MunicipalCaseReference.requireAttachable(returned)
            reference = returned
            mapOf("success" to true, "case" to returned)
        }
        "attach" -> {
            check(createAttempted && token != null && reference != null)
            require(PythonJson.dumps(request["case"]) == PythonJson.dumps(reference!!))
            val photos = prepared!!["photos"] as List<Map<String, Any?>>
            val item = request["photo"] as Map<String, Any?>
            val index = photos.indexOfFirst { PythonJson.dumps(it) == PythonJson.dumps(item) }
            require(index >= 0)
            val bytes = photo(item, index)
            val path = item["path"] as String
            check(attemptedPhotos.add(path)) // Burn BEFORE AddFile, including a lost response.
            val (caseId, webId) = MunicipalCaseReference.requireAttachable(reference!!)
            client.attachPhoto(token!!, caseId, webId, "evidence-${index + 1}.jpg", bytes)
            mapOf("success" to true)
        }
        else -> error("unknown approved-report operation")
    }

    /** Photos of this case not yet burned for attachment, so a batch knows when the case is finished. */
    fun photosRemaining(): Int = ((prepared?.get("photos") as? List<*>)?.size ?: 0) - attemptedPhotos.size

    private fun photo(item: Map<String, Any?>, index: Int): ByteArray {
        require(item.keys == setOf("path", "sha256"))
        require(item["path"] == "photos/approved-${index + 1}.jpg")
        val expected = item["sha256"] as String
        require(Regex("[0-9a-f]{64}").matches(expected))
        val file = File(root, item["path"] as String)
        require(file.canonicalFile.toPath().startsWith(root.canonicalFile.toPath()))
        require(file.isFile && file.length() in 1..1_100_000)
        val data = file.readBytes()
        val actual = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }
        require(actual == expected)
        javax.imageio.stream.MemoryCacheImageInputStream(data.inputStream()).use { input ->
            val readers = javax.imageio.ImageIO.getImageReaders(input)
            require(readers.hasNext())
            val reader = readers.next()
            try {
                reader.setInput(input, true, true)
                require(reader.formatName.equals("jpeg", ignoreCase = true))
                val width = reader.getWidth(0)
                val height = reader.getHeight(0)
                require(width in 1..2560 && height in 1..2560 && width.toLong() * height <= 4_000_000)
                val decoded = reader.read(0)
                require(decoded != null && decoded.width == width && decoded.height == height)
                decoded.flush()
            } finally {
                reader.dispose()
            }
        }
        return data
    }

    companion object {
        private val required = setOf("reportId", "text", "subjectCode", "streetCode", "streetName",
            "houseNumber", "locationDescription", "coordinateX", "coordinateY", "photos")

        fun payload(report: Map<String, Any?>): LinkedHashMap<String, Any?> {
            require(report.keys.containsAll(required) && (report.keys - required - setOf("plate", "plateClass")).isEmpty())
            val text = report["text"] as String
            MunicipalPayloads.checkText(text, "Approved text")
            require(text.trim().length <= 10000)
            val subject = report["subjectCode"] as String
            require(Regex("[0-9]{1,12}").matches(subject))
            val location = report["locationDescription"] as String
            MunicipalPayloads.checkText(location, "Approved location")
            require(location.trim().length <= 1000)
            val street = report["streetCode"] as String
            val name = report["streetName"] as String
            val house = report["houseNumber"] as String
            require(street.isEmpty() || Regex("[0-9]{1,12}").matches(street))
            require(street.isEmpty() == name.isEmpty())
            if (name.isNotEmpty()) MunicipalPayloads.checkText(name, "Street name")
            require(house.isEmpty() || HOUSE_NUMBER.matches(house) && house.length <= HOUSE_NUMBER_MAX_LENGTH)
            require(report["reportId"] is String && (report["reportId"] as String).length in 1..200)
            val plate = report["plate"]
            if (report.containsKey("plateClass")) require(report["plateClass"] is String)
            require(plate == null || plate is String)
            val plateText = plate as? String ?: ""
            if (plateText.isNotEmpty()) {
                val kind = PlateClass.fromCode(report["plateClass"] as? String)
                require(PlateClasses.validDescription(plateText, kind, text))
            } else require(!report.containsKey("plateClass"))
            fun coordinate(key: String, range: IntRange): Int {
                val value = report[key]
                require(value is Int || value is Long)
                val number = (value as Number).toLong()
                require(number in range.first.toLong()..range.last.toLong())
                return number.toInt()
            }
            return linkedMapOf(
                "CaseDescription" to text, "CaseSubjectCode" to subject,
                "CaseStreetCode" to street, "CaseStreetName" to name, "CaseHouseNumber" to house,
                "CaseAddressText" to location,
                "CoordinateX" to coordinate("coordinateX", 200000..240000),
                "CoordinateY" to coordinate("coordinateY", 610000..650000),
                "Language" to 1, "ApplicationCaseNumber" to "ApplicationCaseNumber_VAL")
        }

        @JvmStatic fun main(args: Array<String>) {
            try {
                require(args.isEmpty() && System.getenv("CAR_CI_AUTHORIZED") == "APPROVED_REPORT_ONCE")
                fun env(key: String): String = requireNotNull(System.getenv(key)?.takeIf { it.isNotBlank() })
                val root = File(env("BATCH_PRIVATE_ROOT"))
                val client = OkHttpMunicipalClient(env("J106_SUBSCRIPTION_KEY"), env("J106_APP_USERNAME"),
                    env("J106_APP_PASSWORD"), diagnostic = { diagnostic ->
                        File(root, "response-private.jsonl").appendText(PythonJson.dumps(linkedMapOf(
                            "endpoint" to diagnostic.endpoint, "status" to diagnostic.status,
                            "body" to diagnostic.body, "failure" to diagnostic.failure)) + "\n")
                    })
                val contact = MunicipalPayloads.buildContact(MunicipalPayloads.Reporter(env("REPORTER_FIRST_NAME"),
                    env("REPORTER_LAST_NAME"), env("REPORTER_PHONE"), env("REPORTER_ID_NUMBER"), env("REPORTER_EMAIL")))
                val bridge = ApprovedReportCiBridge(client, contact, root)
                val input = System.`in`.bufferedReader()
                while (true) {
                    val line = StringBuilder()
                    while (true) {
                        val c = input.read()
                        if (c == -1 || c == 10) break
                        require(line.length < 1048576)
                        line.append(c.toChar())
                    }
                    if (line.isEmpty()) break
                    val request = PythonJson.loads(line.toString()) as Map<String, Any?>
                    println(PythonJson.dumps(bridge.call(request)))
                    System.out.flush()
                }
            } catch (_: Throwable) {
                println("{\"success\":false,\"error\":\"APPROVED_REPORT_UNKNOWN_OR_REFUSED\"}")
                System.out.flush()
            }
        }
    }
}
