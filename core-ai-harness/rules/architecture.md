---
name: architecture
description: "Layered architecture constraints - Controller → Service → Repository"
category: architecture
---

# Architecture Rules

## Layer Dependencies

### ✅ Allowed Direction
```
Controller / WebServiceImpl → Service → Repository or framework persistence API
```

### ❌ Forbidden Dependencies
- Controller / WebServiceImpl directly accessing Repository or database APIs
- Service accessing Controller
- Repository accessing Service or Controller

## Package Structure

### Example Layout

Use the target project's existing packages and framework conventions. This is
an example, not a requirement to create every layer in every project.
```
src/main/java/com/example/
├── controller/     # HTTP endpoints
├── service/        # Business logic
├── repository/     # Data access
├── domain/         # Entities and value objects
└── config/         # Configuration
```

### Naming Conventions
- Controllers: `*Controller`
- Services: `*Service`; add an interface/`*ServiceImpl` only for a current responsibility or project convention
- Repositories: `*Repository`
- Entities: Domain model classes

Do not add a repository interface only for hypothetical data-source switching.
FBR/core-ng Services may inject `MongoCollection<T>` directly when that is the
project convention. This does not permit WebServiceImpl to bypass the Service.
FBR DTO/module details are in `fbr-java-boundaries.md`; general data-flow rules
are in `implementation-discipline.md` (sibling rule files).

## Dependency Injection

### ✅ Good
```java
@Service
public class UserService {
    private final UserRepository userRepository;
    
    public UserService(UserRepository userRepository) {
        this.userRepository = userRepository;
    }
}
```

### ❌ Bad
```java
@Controller
public class UserController {
    @Autowired
    private UserRepository userRepository;  // Direct DB access!
}
```

## Transaction Boundaries

- Transactions should start at Service layer
- Repository methods should not have `@Transactional`
- Controller should not manage transactions

## Module Boundaries

### FBR-Specific Rules (when FBR profile enabled)
- `*WebServiceImpl` cannot import from `repository` package
- `*-service-interface` cannot have `@Inject` annotations
- Controllers must be in `controller` package
- Kafka handlers must be in `kafka` package
