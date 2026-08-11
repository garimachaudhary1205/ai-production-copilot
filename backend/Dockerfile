# syntax=docker/dockerfile:1

# ---- Stage 1: build the jar with Maven (guaranteed build path) ----
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /app

# Cache dependencies first
COPY pom.xml .
RUN mvn -q -B dependency:go-offline

# Build
COPY src ./src
RUN mvn -q -B -DskipTests package

# ---- Stage 2: minimal runtime ----
FROM eclipse-temurin:21-jre AS runtime
WORKDIR /app

# Copy the fat jar (exclude the *.original produced by the boot plugin)
COPY --from=build /app/target/copilot-backend-*.jar /app/app.jar

EXPOSE 8080

ENV AI_SERVICE_URL=http://localhost:8000

ENTRYPOINT ["java", "-jar", "/app/app.jar"]
