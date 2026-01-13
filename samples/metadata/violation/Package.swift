// swift-tools-version: 6.0
// The swift-tools-version declares the minimum version of Swift required to build this package.

import PackageDescription

let package = Package(
    name: "Axe",
    platforms: [
        .macOS(.v12)
    ],
    products: [
        .library(
            name: "Axe",
            targets: ["Axe"]
        )
    ],
    targets: [
        .target(
            name: "Axe"
        ),
        .testTarget(
            name: "AxeTests",
            dependencies: ["Axe"]
        ),
        .testTarget(
            name: "AxeIntegrationTests",
            dependencies: ["Axe"],
            path: "Tests/AxeIntegrationTests"
        ),
    ]
)
