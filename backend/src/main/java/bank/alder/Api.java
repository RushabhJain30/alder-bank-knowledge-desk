package bank.alder;

import com.fasterxml.jackson.databind.JsonNode;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.availability.ApplicationAvailability;
import org.springframework.boot.availability.ReadinessState;
import org.springframework.http.*;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api")
class Api {
    private static final Set<String> DEPARTMENTS = Set.of("", "People", "Technology", "Payments");
    private final DemoSessions sessions;
    private final Documents documents;
    private final RestClient agent;
    private final String agentKey;
    private final ApplicationAvailability availability;

    Api(DemoSessions sessions, Documents documents, ApplicationAvailability availability,
        @Value("${AGENT_URL:http://localhost:8000}") String agentUrl,
        @Value("${AGENT_KEY:local-demo-service}") String agentKey) {
        this.sessions = sessions;
        this.availability = availability;
        this.documents = documents;
        this.agentKey = agentKey;
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(3));
        factory.setReadTimeout(Duration.ofSeconds(65));
        this.agent = RestClient.builder().baseUrl(agentUrl).requestFactory(factory).build();
    }

    record SignIn(String employee) {}
    record Question(String query, String department, String mode) {}

    @GetMapping("/health")
    Map<String, String> health() {
        if (availability.getReadinessState() != ReadinessState.ACCEPTING_TRAFFIC) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
        }
        return Map.of("status", "ready");
    }

    @PostMapping(value = "/session", consumes = MediaType.APPLICATION_JSON_VALUE)
    ResponseEntity<DemoSessions.Employee> signIn(@RequestBody SignIn body,
            @CookieValue(name = DemoSessions.COOKIE, required = false) String previous) {
        String token = sessions.signIn(body.employee(), previous);
        var cookie = ResponseCookie.from(DemoSessions.COOKIE, token)
            .httpOnly(true).sameSite("Strict").path("/").maxAge(Duration.ofHours(1)).build();
        return ResponseEntity.ok().header(HttpHeaders.SET_COOKIE, cookie.toString()).body(sessions.require(token));
    }

    @GetMapping("/session")
    DemoSessions.Employee session(@CookieValue(name = DemoSessions.COOKIE, required = false) String token) {
        return sessions.require(token);
    }

    @GetMapping("/search")
    List<Documents.Hit> search(@RequestParam String q, @RequestParam(defaultValue = "") String department,
            @CookieValue(name = DemoSessions.COOKIE, required = false) String token) {
        var employee = sessions.require(token);
        validate(q, department);
        return documents.search(q.trim(), department, employee);
    }

    @GetMapping("/documents/{id}")
    Documents.Document document(@PathVariable String id,
            @CookieValue(name = DemoSessions.COOKIE, required = false) String token) {
        return documents.read(id, sessions.require(token));
    }

    @PostMapping(value = "/ask", consumes = MediaType.APPLICATION_JSON_VALUE)
    JsonNode ask(@RequestBody Question body,
            @CookieValue(name = DemoSessions.COOKIE, required = false) String token) {
        sessions.require(token);
        validate(body.query(), body.department());
        if (!"demo".equals(body.mode()) && !"live".equals(body.mode())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "mode must be \"demo\" or \"live\".");
        }
        try {
            return agent.post().uri("/answer")
                .header("X-Agent-Key", agentKey)
                .header("X-Search-Session", token)
                .contentType(MediaType.APPLICATION_JSON).body(body)
                .retrieve().body(JsonNode.class);
        } catch (org.springframework.web.client.HttpClientErrorException.Conflict unavailable) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "Live mode requires configuration.");
        } catch (RestClientException failure) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Answer service unavailable.");
        }
    }

    private void validate(String query, String department) {
        if (query == null || query.isBlank() || query.length() > 300) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Query must be 1 to 300 characters.");
        }
        if (department == null || !DEPARTMENTS.contains(department)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Unknown department.");
        }
    }
}
