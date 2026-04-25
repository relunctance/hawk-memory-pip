from setuptools import setup, find_packages

setup(
    name="hawk-memory-pip",
    version="0.1.0",
    description="Python thin wrapper for hawk-memory",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    author="hawk team",
    author_email="hawk@gql.ai",
    url="https://github.com/relunctance/hawk-memory",
    packages=find_packages(),
    install_requires=["requests"],
    entry_points={
        "console_scripts": [
            "hawk-memory=hawk_memory.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "License :: OSI Approved :: Apache Software License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    license="Apache 2.0",
)
