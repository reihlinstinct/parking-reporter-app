package io.github.reihlinstinct.reporter.municipal

/** Offline package admission using the same payload and plate checks as live bridges.
 * No client, credentials, login, contact or filing operation exists in this entry point.
 * Input and errors stay on private stdio; output is one content-free result token.
 */
object ApprovedReportPreflight {
    @Suppress("UNCHECKED_CAST")
    fun validate(reports: List<Map<String, Any?>>) {
        require(reports.size in 1..20)
        reports.forEach { ApprovedReportCiBridge.payload(it) }
    }

    @JvmStatic fun main(args: Array<String>) {
        try {
            require(args.isEmpty())
            val reader = System.`in`.reader(Charsets.UTF_8)
            val text = StringBuilder()
            while (true) {
                val c = reader.read()
                if (c == -1) break
                require(text.length < 1_048_576)
                text.append(c.toChar())
            }
            @Suppress("UNCHECKED_CAST")
            val reports = PythonJson.loads(text.toString()) as List<Map<String, Any?>>
            validate(reports)
            println("APPROVED_REPORT_PREFLIGHT_PASS")
        } catch (_: Throwable) {
            println("APPROVED_REPORT_PREFLIGHT_REFUSED")
            kotlin.system.exitProcess(1)
        }
    }
}
